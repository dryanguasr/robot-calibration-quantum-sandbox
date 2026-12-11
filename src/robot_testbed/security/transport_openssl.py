"""Adaptador de la API pública de OpenSSL 3 para el canal TLS local."""

import ctypes as ct
import ctypes.util
import os
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path


P, I, L, S = ct.c_void_p, ct.c_int, ct.c_long, ct.c_char_p
IP = ct.POINTER(I)
TLS13 = 0x0304
# Macros públicas de ssl.h, compartidas por OpenSSL 3.x.
SET_GROUPS_LIST, SET_MIN_PROTO, SET_MAX_PROTO, GET_GROUP = 92, 123, 124, 134


class TransportError(RuntimeError):
    pass


def _libraries():
    if os.name == "nt":
        candidates = [
            (Path(sys.base_prefix) / "DLLs", "lib{}-3.dll"),
            (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/mingw64/bin",
             "lib{}-3-x64.dll"),
        ]
        for folder, template in candidates:
            crypto, ssl = (folder / template.format(name) for name in ("crypto", "ssl"))
            if crypto.is_file() and ssl.is_file():
                return ct.CDLL(str(crypto)), ct.CDLL(str(ssl))
        raise TransportError("No se encontraron DLL de OpenSSL 3.")
    paths = [ct.util.find_library(name) for name in ("crypto", "ssl")]
    if not all(paths):
        raise TransportError("No se encontraron libcrypto y libssl.")
    return tuple(ct.CDLL(path) for path in paths)


class TlsLibrary:
    def __init__(self):
        try:
            self._bind()
        except (AttributeError, OSError) as exc:
            raise TransportError(f"API OpenSSL 3 no disponible: {exc}") from exc

    def _bind(self):
        crypto, ssl = _libraries()
        self.libraries = [str(lib._name) for lib in (crypto, ssl)]
        def bind(lib, name, result, *args):
            fn = getattr(lib, name)
            fn.restype = result
            fn.argtypes = list(args)
            setattr(self, name, fn)

        for name, result, *args in (
            ("OpenSSL_version", S, I), ("ERR_get_error", ct.c_ulong),
            ("ERR_error_string_n", None, ct.c_ulong, P, ct.c_size_t),
            ("EVP_PKEY_Q_keygen", P, P, S, S), ("EVP_PKEY_free", None, P),
            ("X509_new", P), ("X509_free", None, P), ("X509_set_version", I, P, L),
            ("X509_get_serialNumber", P, P), ("ASN1_INTEGER_set", I, P, L),
            ("X509_getm_notBefore", P, P), ("X509_getm_notAfter", P, P),
            ("X509_gmtime_adj", P, P, L), ("X509_get_subject_name", P, P),
            ("X509_NAME_add_entry_by_txt", I, P, S, I, S, I, I, I),
            ("X509_set_issuer_name", I, P, P), ("X509_set_pubkey", I, P, P),
            ("OBJ_txt2nid", I, S), ("OBJ_nid2sn", S, I),
            ("X509V3_EXT_conf_nid", P, P, P, I, S), ("X509_add_ext", I, P, P, I),
            ("X509_EXTENSION_free", None, P), ("X509_sign", I, P, P, P),
            ("X509_STORE_add_cert", I, P, P),
            ("BIO_number_read", ct.c_uint64, P), ("BIO_number_written", ct.c_uint64, P),
        ):
            bind(crypto, name, result, *args)
        for name, result, *args in (
            ("TLS_method", P), ("SSL_CTX_new", P, P), ("SSL_CTX_free", None, P),
            ("SSL_CTX_ctrl", L, P, I, L, P), ("SSL_CTX_set_ciphersuites", I, P, S),
            ("SSL_CTX_set_num_tickets", I, P, ct.c_size_t),
            ("SSL_CTX_set_verify", None, P, I, P), ("SSL_CTX_get_cert_store", P, P),
            ("SSL_CTX_use_certificate", I, P, P), ("SSL_CTX_use_PrivateKey", I, P, P),
            ("SSL_CTX_check_private_key", I, P), ("SSL_new", P, P), ("SSL_free", None, P),
            ("SSL_set_fd", I, P, I), ("SSL_accept", I, P), ("SSL_connect", I, P), ("SSL_shutdown", I, P),
            ("SSL_set1_host", I, P, S), ("SSL_get0_peername", S, P),
            ("SSL_get_verify_result", L, P),
            ("SSL_ctrl", L, P, I, L, P), ("SSL_group_to_name", S, P, I),
            ("SSL_get_peer_signature_type_nid", I, P, IP), ("SSL_get_version", S, P),
            ("SSL_get_current_cipher", P, P), ("SSL_CIPHER_get_name", S, P),
            ("SSL_get_rbio", P, P), ("SSL_get_wbio", P, P),
            ("SSL_write", I, P, P, I), ("SSL_read", I, P, P, I),
            ("SSL_session_reused", I, P),
        ):
            bind(ssl, name, result, *args)
        self.version = self.OpenSSL_version(0).decode("ascii")

    def check(self, result, operation):
        if result is None or result <= 0:
            errors = []
            while code := self.ERR_get_error():
                buffer = ct.create_string_buffer(256)
                self.ERR_error_string_n(code, buffer, len(buffer))
                errors.append(buffer.value.decode("ascii", errors="replace"))
            raise TransportError(f"{operation}: " + ", ".join(errors or ["falló"]))
        return result

    @contextmanager
    def identity(self):
        """Crea una identidad Ed25519 de laboratorio y la destruye en memoria."""
        with ExitStack() as cleanup:
            key = self.check(self.EVP_PKEY_Q_keygen(None, None, b"ED25519"), "EVP keygen")
            cleanup.callback(self.EVP_PKEY_free, key)
            cert = self.check(self.X509_new(), "X509_new")
            cleanup.callback(self.X509_free, cert)
            self.check(self.X509_set_version(cert, 2), "X509 v3")
            self.check(self.ASN1_INTEGER_set(self.X509_get_serialNumber(cert), 1), "serial")
            self.check(self.X509_gmtime_adj(self.X509_getm_notBefore(cert), -60), "notBefore")
            self.check(self.X509_gmtime_adj(self.X509_getm_notAfter(cert), 3600), "notAfter")
            subject = self.X509_get_subject_name(cert)
            self.check(self.X509_NAME_add_entry_by_txt(
                subject, b"CN", 0x1001, b"localhost", -1, -1, 0), "CN")
            self.check(self.X509_set_issuer_name(cert, subject), "issuer")
            nid = self.OBJ_txt2nid(b"subjectAltName")
            extension = self.check(self.X509V3_EXT_conf_nid(None, None, nid, b"DNS:localhost"), "SAN")
            cleanup.callback(self.X509_EXTENSION_free, extension)
            self.check(self.X509_add_ext(cert, extension, -1), "SAN extension")
            self.check(self.X509_set_pubkey(cert, key), "certificate key")
            self.check(self.X509_sign(cert, key, None), "X509_sign")
            yield cert, key

    @contextmanager
    def contexts(self, group, identity, trusted=True):
        cert, key = identity
        with ExitStack() as cleanup:
            def new_context():
                ctx = self.check(self.SSL_CTX_new(self.TLS_method()), "SSL_CTX_new")
                cleanup.callback(self.SSL_CTX_free, ctx)
                self.check(self.SSL_CTX_ctrl(ctx, SET_MIN_PROTO, TLS13, None), "TLS minimum")
                self.check(self.SSL_CTX_ctrl(ctx, SET_MAX_PROTO, TLS13, None), "TLS maximum")
                self.check(self.SSL_CTX_ctrl(ctx, SET_GROUPS_LIST, 0, group.encode()), "TLS group " + group)
                self.check(self.SSL_CTX_set_ciphersuites(ctx, b"TLS_AES_128_GCM_SHA256"), "AEAD")
                return ctx
            server, client = new_context(), new_context()
            self.check(self.SSL_CTX_set_num_tickets(server, 0), "disable tickets")
            self.check(self.SSL_CTX_use_certificate(server, cert), "server certificate")
            self.check(self.SSL_CTX_use_PrivateKey(server, key), "server key")
            self.check(self.SSL_CTX_check_private_key(server), "server key match")
            self.SSL_CTX_set_verify(client, 1, None)  # SSL_VERIFY_PEER
            if trusted:
                self.check(self.X509_STORE_add_cert(self.SSL_CTX_get_cert_store(client), cert),
                           "trust experimental certificate")
            yield server, client

    @contextmanager
    def connection(self, ctx, sock):
        tls = self.check(self.SSL_new(ctx), "SSL_new")
        try:
            self.check(self.SSL_set_fd(tls, sock.fileno()), "SSL_set_fd")
            yield tls
        finally:
            self.SSL_free(tls)

    def negotiated(self, conn, group):
        actual = self.SSL_group_to_name(conn, self.SSL_ctrl(conn, GET_GROUP, 0, None))
        signature_nid = I()
        self.check(self.SSL_get_peer_signature_type_nid(conn, ct.byref(signature_nid)),
                   "peer CertificateVerify")
        signature = self.OBJ_nid2sn(signature_nid.value).decode("ascii")
        protocol = self.SSL_get_version(conn).decode("ascii")
        cipher = self.SSL_CIPHER_get_name(self.SSL_get_current_cipher(conn)).decode("ascii")
        peername = self.SSL_get0_peername(conn)
        if (not actual or actual.decode().lower() != group.lower() or signature.upper() != "ED25519"
                or protocol != "TLSv1.3" or cipher != "TLS_AES_128_GCM_SHA256"
                or peername != b"localhost" or self.SSL_get_verify_result(conn) != 0
                or self.SSL_session_reused(conn)):
            raise TransportError("La negociación no satisface la política del experimento.")
        return dict(group=actual.decode(), protocol=protocol, cipher=cipher, signature=signature,
                    verified_host=peername.decode("ascii"), session_reused=False,
                    handshake_rx_bytes=self.BIO_number_read(self.SSL_get_rbio(conn)),
                    handshake_tx_bytes=self.BIO_number_written(self.SSL_get_wbio(conn)))

    def send(self, conn, data):
        written = self.check(self.SSL_write(conn, data, len(data)), "SSL_write")
        if written != len(data):
            raise TransportError("Escritura TLS parcial.")

    def receive(self, conn, size):
        chunks = bytearray()
        buffer = ct.create_string_buffer(size)
        while len(chunks) < size:
            count = self.check(self.SSL_read(conn, buffer, size - len(chunks)), "SSL_read")
            chunks.extend(buffer[:count])
        return bytes(chunks)
