"""Enlace a la API pública EVP de OpenSSL 3; las claves solo residen en memoria."""

import ctypes as ct
from ctypes.util import find_library
from contextlib import contextmanager
import os
from pathlib import Path
import sys


SIGNATURES = ("Ed25519", "ML-DSA-44", "ML-DSA-65", "ML-DSA-87")
KEMS = ("ML-KEM-512", "ML-KEM-768", "ML-KEM-1024")
ALGORITHMS = ("X25519", *KEMS, *SIGNATURES)


class BackendUnavailable(RuntimeError):
    """La biblioteca o el algoritmo solicitado no está disponible."""


def _algorithm(name, allowed):
    for candidate in allowed:
        if candidate.upper() == name.upper():
            return candidate.encode("ascii")
    raise ValueError(f"unsupported algorithm: {name}")


def _library_path():
    configured = os.environ.get("ROBOT_TESTBED_LIBCRYPTO")
    if configured:
        return configured
    if os.name == "nt":
        bundled = Path(sys.base_prefix) / "DLLs/libcrypto-3.dll"
        if bundled.is_file():
            probe = ct.CDLL(str(bundled))
            probe.OpenSSL_version_num.restype = ct.c_ulong
            if probe.OpenSSL_version_num() >= 0x30500000:
                return str(bundled)
        git = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git"
        library = git / "mingw64/bin/libcrypto-3-x64.dll"
        if library.is_file():
            return str(library)
        if bundled.is_file():
            return str(bundled)
        return "libcrypto-3-x64.dll"
    return find_library("crypto") or "libcrypto.so.3"


class CryptoBackend:
    """Genera PKCS#8/SPKI DER y firma o verifica los bytes exactos del mensaje."""

    def __init__(self):
        self.library = _library_path()
        try:
            self.api = ct.CDLL(self.library)
            self._bind()
        except (OSError, AttributeError) as exc:
            raise BackendUnavailable(f"OpenSSL 3 EVP unavailable: {self.library}") from exc
        self.version = self.api.OpenSSL_version(0).decode("ascii")

    def _bind(self):
        pointer, string = ct.c_void_p, ct.c_char_p
        size, integer = ct.c_size_t, ct.c_int
        out_pointer, out_size = ct.POINTER(pointer), ct.POINTER(size)
        signatures = {
            "OpenSSL_version": (string, integer),
            "ERR_clear_error": (None,),
            "EVP_PKEY_CTX_new_from_name": (pointer, pointer, string, string),
            "EVP_PKEY_CTX_new_from_pkey": (pointer, pointer, pointer, string),
            "EVP_PKEY_CTX_free": (None, pointer),
            "EVP_PKEY_keygen_init": (integer, pointer),
            "EVP_PKEY_generate": (integer, pointer, out_pointer),
            "EVP_PKEY_free": (None, pointer),
            "EVP_PKEY_is_a": (integer, pointer, string),
            "EVP_PKEY2PKCS8": (pointer, pointer),
            "EVP_PKCS82PKEY": (pointer, pointer),
            "PKCS8_PRIV_KEY_INFO_free": (None, pointer),
            "i2d_PKCS8_PRIV_KEY_INFO": (integer, pointer, out_pointer),
            "i2d_PUBKEY": (integer, pointer, out_pointer),
            "d2i_PKCS8_PRIV_KEY_INFO": (pointer, out_pointer, out_pointer, ct.c_long),
            "d2i_PUBKEY": (pointer, out_pointer, out_pointer, ct.c_long),
            "EVP_MD_CTX_new": (pointer,),
            "EVP_MD_CTX_free": (None, pointer),
            "EVP_DigestSignInit_ex": (integer, pointer, out_pointer, string, pointer, string, pointer, pointer),
            "EVP_DigestVerifyInit_ex": (integer, pointer, out_pointer, string, pointer, string, pointer, pointer),
            "EVP_DigestSign": (integer, pointer, pointer, out_size, pointer, size),
            "EVP_DigestVerify": (integer, pointer, pointer, size, pointer, size),
            "EVP_PKEY_derive_init": (integer, pointer),
            "EVP_PKEY_derive_set_peer": (integer, pointer, pointer),
            "EVP_PKEY_derive": (integer, pointer, pointer, out_size),
            "EVP_PKEY_encapsulate_init": (integer, pointer, pointer),
            "EVP_PKEY_encapsulate": (integer, pointer, pointer, out_size, pointer, out_size),
            "EVP_PKEY_decapsulate_init": (integer, pointer, pointer),
            "EVP_PKEY_decapsulate": (integer, pointer, pointer, out_size, pointer, size),
        }
        for name, (result, *args) in signatures.items():
            function = getattr(self.api, name)
            function.argtypes = args
            function.restype = result

    def _check(self, code, operation):
        if not code or code < 0:
            self.api.ERR_clear_error()
            raise RuntimeError(f"OpenSSL failed: {operation}")
        return code

    @contextmanager
    def _owned(self, pointer, release, operation):
        self._check(pointer, operation)
        try:
            yield pointer
        finally:
            release(pointer)

    @contextmanager
    def generated_key(self, algorithm):
        api = self.api
        name = _algorithm(algorithm, ALGORITHMS)
        context = api.EVP_PKEY_CTX_new_from_name(None, name, None)
        if not context:
            api.ERR_clear_error()
            raise BackendUnavailable(f"{algorithm} unavailable in {self.version}")
        with self._owned(context, api.EVP_PKEY_CTX_free, "keygen context"):
            self._check(api.EVP_PKEY_keygen_init(context), "keygen init")
            key = ct.c_void_p()
            self._check(api.EVP_PKEY_generate(context, ct.byref(key)), "keygen")
        with self._owned(key.value, api.EVP_PKEY_free, "key") as handle:
            yield handle

    def _encode(self, encoder, obj):
        size = self._check(encoder(obj, None), "DER size")
        output = ct.create_string_buffer(size)
        cursor = ct.c_void_p(ct.addressof(output))
        if self._check(encoder(obj, ct.byref(cursor)), "DER encoding") != size:
            raise RuntimeError("inconsistent DER size")
        return output.raw

    def encode_keypair(self, key):
        api = self.api
        with self._owned(api.EVP_PKEY2PKCS8(key), api.PKCS8_PRIV_KEY_INFO_free, "PKCS8") as info:
            private = self._encode(api.i2d_PKCS8_PRIV_KEY_INFO, info)
        return private, self._encode(api.i2d_PUBKEY, key)

    def generate_keypair(self, algorithm):
        with self.generated_key(algorithm) as key:
            return self.encode_keypair(key)

    @contextmanager
    def decoded_key(self, algorithm, data, private=False):
        api = self.api
        name = _algorithm(algorithm, ALGORITHMS)
        if not isinstance(data, bytes) or not 0 < len(data) <= 65536:
            raise ValueError("invalid DER length")
        source = ct.c_char_p(data)
        start = ct.cast(source, ct.c_void_p).value
        cursor = ct.c_void_p(start)
        decoder = api.d2i_PKCS8_PRIV_KEY_INFO if private else api.d2i_PUBKEY
        obj = decoder(None, ct.byref(cursor), len(data))
        if not obj:
            api.ERR_clear_error()
            raise ValueError("invalid DER key")
        if private:
            with self._owned(obj, api.PKCS8_PRIV_KEY_INFO_free, "PKCS8") as info:
                obj = api.EVP_PKCS82PKEY(info)
            if not obj:
                api.ERR_clear_error()
                raise ValueError("invalid private key")
        with self._owned(obj, api.EVP_PKEY_free, "decoded key") as key:
            if cursor.value != start + len(data) or api.EVP_PKEY_is_a(key, name) != 1:
                raise ValueError("key type or DER length mismatch")
            yield key

    def sign_key(self, key, message):
        api = self.api
        with self._owned(api.EVP_MD_CTX_new(), api.EVP_MD_CTX_free, "signature context") as ctx:
            self._check(api.EVP_DigestSignInit_ex(ctx, None, None, None, None, key, None), "sign init")
            size = ct.c_size_t()
            self._check(api.EVP_DigestSign(ctx, None, ct.byref(size), message, len(message)), "signature size")
            signature = ct.create_string_buffer(size.value)
            self._check(api.EVP_DigestSign(ctx, signature, ct.byref(size), message, len(message)), "sign")
            return signature.raw[:size.value]

    def verify_key(self, key, message, signature):
        api = self.api
        with self._owned(api.EVP_MD_CTX_new(), api.EVP_MD_CTX_free, "verification context") as ctx:
            self._check(api.EVP_DigestVerifyInit_ex(ctx, None, None, None, None, key, None), "verify init")
            result = api.EVP_DigestVerify(ctx, signature, len(signature), message, len(message))
            if result != 1:
                api.ERR_clear_error()
            return result == 1

    def sign(self, algorithm, private_der, message):
        _algorithm(algorithm, SIGNATURES)
        with self.decoded_key(algorithm, private_der, private=True) as key:
            return self.sign_key(key, message)

    def verify(self, algorithm, public_der, message, signature):
        _algorithm(algorithm, SIGNATURES)
        try:
            with self.decoded_key(algorithm, public_der) as key:
                return self.verify_key(key, message, signature)
        except ValueError:
            return False

    def _context(self, key):
        api = self.api
        return self._owned(api.EVP_PKEY_CTX_new_from_pkey(None, key, None), api.EVP_PKEY_CTX_free, "key context")

    def derive(self, private_key, peer_public_key):
        api = self.api
        with self._context(private_key) as ctx:
            self._check(api.EVP_PKEY_derive_init(ctx), "derive init")
            self._check(api.EVP_PKEY_derive_set_peer(ctx, peer_public_key), "derive peer")
            size = ct.c_size_t()
            self._check(api.EVP_PKEY_derive(ctx, None, ct.byref(size)), "derive size")
            secret = ct.create_string_buffer(size.value)
            self._check(api.EVP_PKEY_derive(ctx, secret, ct.byref(size)), "derive")
            return secret.raw[:size.value]

    def encapsulate(self, public_key):
        api = self.api
        with self._context(public_key) as ctx:
            self._check(api.EVP_PKEY_encapsulate_init(ctx, None), "encapsulate init")
            wrapped_size, secret_size = ct.c_size_t(), ct.c_size_t()
            self._check(api.EVP_PKEY_encapsulate(ctx, None, ct.byref(wrapped_size), None, ct.byref(secret_size)), "KEM sizes")
            wrapped, secret = ct.create_string_buffer(wrapped_size.value), ct.create_string_buffer(secret_size.value)
            self._check(api.EVP_PKEY_encapsulate(ctx, wrapped, ct.byref(wrapped_size), secret, ct.byref(secret_size)), "encapsulate")
            return wrapped.raw[:wrapped_size.value], secret.raw[:secret_size.value]

    def decapsulate(self, private_key, ciphertext):
        api = self.api
        with self._context(private_key) as ctx:
            self._check(api.EVP_PKEY_decapsulate_init(ctx, None), "decapsulate init")
            size = ct.c_size_t()
            self._check(api.EVP_PKEY_decapsulate(ctx, None, ct.byref(size), ciphertext, len(ciphertext)), "secret size")
            secret = ct.create_string_buffer(size.value)
            self._check(api.EVP_PKEY_decapsulate(ctx, secret, ct.byref(size), ciphertext, len(ciphertext)), "decapsulate")
            return secret.raw[:size.value]
