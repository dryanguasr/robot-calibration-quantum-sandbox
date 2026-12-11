"""Projection and flat-shaded meshes for the simulated robot, with metre-scale scenes."""

from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image


BEFORE = (244, 120, 97)
AFTER = (75, 221, 195)
TARGET = (255, 210, 122)
STEEL = (85, 107, 133)
DARK = (34, 51, 71)
LIGHT = np.array([-.38, -.62, .69])
BOX_FACES = np.array(
    [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5],
     [2, 3, 7, 6], [3, 0, 4, 7]]
)
BOX_VERTICES = np.array(
    [[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
     [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]]
)


def unit(vector):
    return vector / np.linalg.norm(vector)


@dataclass
class Camera:
    center: np.ndarray
    forward: np.ndarray
    right: np.ndarray
    up: np.ndarray
    width: int
    height: int
    scale: float
    perspective: bool

    @classmethod
    def look(cls, center, aim, up, width, height, scale, perspective=False):
        forward = unit(aim - center)
        right = unit(np.cross(forward, up))
        return cls(center, forward, right, np.cross(right, forward), width, height,
                   scale, perspective)

    def view(self, xyz):
        rel = np.asarray(xyz) - self.center
        depth = rel @ self.forward
        magnification = self.scale / np.maximum(.015, depth) if self.perspective else self.scale
        x = self.width / 2 + (rel @ self.right) * magnification
        y = self.height / 2 - (rel @ self.up) * magnification
        return np.stack((x, y), axis=-1), depth


@lru_cache(maxsize=12)
def background(width, height):
    start = np.array([15, 26, 41])
    end = np.array([28, 46, 66])
    y, x = np.mgrid[:height, :width]
    light = np.exp(-4 * ((x / width - .53) ** 2 + (y / height - .54) ** 2))
    return np.uint8(start + light[..., None] * (end - start))


@lru_cache(maxsize=5)
def tube_template(sides):
    angle = np.arange(sides) * (2 * np.pi / sides)
    xy = np.column_stack((np.cos(angle), np.sin(angle)))
    i = np.arange(sides)
    j = np.roll(i, -1)
    return xy, np.column_stack((i, j, j+sides, i+sides))


def shade(color, normal):
    mix = np.clip(.47 + .65 * (normal @ LIGHT), .36, 1.13)
    return np.clip(np.asarray(color)[None, :] * mix[:, None], 0, 255).astype(int)


class Scene:
    def __init__(self, camera):
        self.camera = camera
        self.image = background(camera.width, camera.height).copy()
        self.faces = []

    def mesh(self, vertices, faces, color):
        poly = vertices[faces]
        normal = np.cross(poly[:, 1] - poly[:, 0], poly[:, 2] - poly[:, 0])
        lengths = np.linalg.norm(normal, axis=1)
        normal /= np.maximum(1e-14, lengths[:, None])
        center = poly.mean(axis=1)
        camera_direction = self.camera.center - center if self.camera.perspective else -self.camera.forward
        keep = (normal * camera_direction).sum(axis=1) > 0
        if not np.any(keep):
            return
        xy, depth = self.camera.view(poly[keep])
        colors = shade(color, normal[keep])
        for points, depths, rgb in zip(xy, depth, colors):
            if depths.min() <= .014:
                continue
            if (np.all(points[:, 0] < -2) or np.all(points[:, 1] < -2)
                    or np.all(points[:, 0] > self.camera.width + 2)
                    or np.all(points[:, 1] > self.camera.height + 2)):
                continue
            self.faces.append((depths.mean(), np.rint(points).astype(np.int32), tuple(rgb.tolist())))

    def box(self, center, size, color, rotation=None):
        xyz = BOX_VERTICES * (np.asarray(size) * .5)
        if rotation is not None:
            xyz = xyz @ rotation.T
        self.mesh(xyz + center, BOX_FACES, color)

    def tube(self, a, b, radius, color, sides=10, end_radius=None):
        span = b - a
        length = np.linalg.norm(span)
        if length < .00001:
            return
        axis = span / length
        ref = np.array([0., 0., 1.]) if abs(axis[2]) < .85 else np.array([0., 1., 0.])
        across = unit(np.cross(ref, axis))
        basis = np.stack((across, np.cross(axis, across)))
        uv, sides_faces = tube_template(sides)
        uv = uv @ basis
        r1 = radius if end_radius is None else end_radius
        xyz = np.vstack((a + radius * uv, b + r1 * uv))
        self.mesh(xyz, sides_faces, color)
        caps = np.arange(sides)[None, :]
        self.mesh(xyz, caps[:, ::-1], color)
        self.mesh(xyz, caps + sides, color)

    def polyline(self, xyz, color, width=1, closed=False):
        xy, depth = self.camera.view(xyz)
        pieces = np.split(np.arange(len(xy)), np.where(depth <= .019)[0])
        for piece in pieces:
            part = piece[depth[piece] > .019]
            if len(part) >= 2:
                pixels = np.ascontiguousarray(np.rint(xy[part]).astype(np.int32))
                cv2.polylines(self.image, [pixels], closed and len(part) == len(xy),
                              color, width, cv2.LINE_AA)

    def dot(self, xyz, color, radius=4, hollow=False):
        xy, depth = self.camera.view(xyz)
        if depth > .019 and np.all(np.isfinite(xy)):
            cv2.circle(self.image, tuple(np.rint(xy).astype(int)), radius, color,
                       1 if hollow else -1, cv2.LINE_AA)

    def polygon(self, xyz, color):
        xy, depth = self.camera.view(xyz)
        if np.min(depth) > .019:
            cv2.fillConvexPoly(self.image, np.rint(xy).astype(np.int32), color, cv2.LINE_AA)

    def finish(self):
        for _, points, rgb in sorted(self.faces, key=lambda face: -face[0]):
            cv2.fillConvexPoly(self.image, points, rgb, cv2.LINE_AA)
        self.faces.clear()


def contrast(color, fraction):
    return tuple(int(x) for x in np.asarray(color) * fraction)


def blend(base, foreground, fraction):
    return tuple(int(x) for x in (np.asarray(base) * (1 - fraction) + np.asarray(foreground) * fraction))


def arc(center, radius, count=48):
    a = np.linspace(0, 2 * np.pi, count)
    return center + radius * np.column_stack((np.cos(a), np.sin(a), np.zeros_like(a)))


def stage(scene, floor, anchor, wrist):
    """Draw a lit floor and faint 100 mm fiducial grid."""
    center = np.asarray(anchor)[:2]
    if wrist:
        origin = np.round(center, 1)
        for coordinate in (0, 1):
            for value in np.arange(-3, 4) * .1:
                line = np.column_stack((np.tile(origin, (2, 1)), [floor, floor]))
                line[:, coordinate] += value
                line[:, 1-coordinate] += [-.3, .3]
                scene.polyline(line, (43, 65, 84))
        return
    scene.polygon(np.array([[-.30, -.49, floor], [.75, -.49, floor],
                            [.75, .49, floor], [-.30, .49, floor]]), (27, 45, 62))
    for x in np.arange(-.30, .751, .05):
        major = round(x * 20) % 2 == 0
        scene.polyline([[x, -.49, floor], [x, .49, floor]], (39, 61, 80) if major else (33, 52, 70))
    for y in np.arange(-.45, .451, .05):
        major = round(y * 20) % 2 == 0
        scene.polyline([[-.30, y, floor], [.75, y, floor]], (39, 61, 80) if major else (33, 52, 70))
    scene.polyline([[-.30, -.49, floor], [.75, -.49, floor], [.75, .49, floor],
                    [-.30, .49, floor]], (66, 97, 117), closed=True)


def draw_station(scene, point, color, floor, *, dashed=False):
    xy = np.asarray(point)[:2]
    z = floor + .0015
    outer = np.array([[-.036, -.036], [.036, -.036], [.036, .036], [-.036, .036]])
    points = np.column_stack((outer + xy, np.full(4, z)))
    scene.polygon(points, blend((27, 45, 62), color, .12))
    joined = np.vstack((points, points[:1]))
    for a, b in zip(joined[:-1], joined[1:]):
        if dashed:
            scene.polyline([a, a + .31*(b-a)], color, 2)
            scene.polyline([a + .69*(b-a), b], color, 2)
        else:
            scene.polyline([a, b], color, 1)
    c = np.r_[xy, z]
    for axis in (np.array([.014, 0., 0.]), np.array([0., .014, 0.])):
        scene.polyline([c-axis, c+axis], color, 1)


def skid_shadow(scene, frames, floor):
    points = frames[:, :3, 3].copy()
    points[:, :2] += points[:, 2:] * np.array([.22, .16])
    points[:, 2] = floor + .001
    xy, depth = scene.camera.view(points)
    if np.min(depth) > .02:
        cv2.polylines(scene.image, [np.rint(xy).astype(np.int32)], False, (20, 35, 49),
                      max(4, scene.camera.height // 34), cv2.LINE_AA)


def robot(scene, frames, color, jaw, *, wrist=False, ghost=False):
    q = frames[:, :3, 3]
    if not wrist:
        plinth = q[0].copy()
        plinth[2] -= .003
        normal = np.array([0., 0., 1.])
        scene.tube(plinth - .006*normal, plinth + .019*normal, .069, STEEL, 18)
        scene.tube(plinth + .018*normal, plinth + .033*normal, .058, DARK, 18)
        for i, (a, b) in enumerate(zip(q[:5], q[1:6])):
            length = np.linalg.norm(b - a)
            if length < .012:
                continue
            radius = (.047, .034, .028, .021, .019)[i]
            unit_link = (b-a) / length
            if i == 0:
                scene.tube(a+.023*unit_link, b-.015*unit_link, radius*.92, DARK, 16, radius*.72)
                scene.tube(a+.045*unit_link, a+.061*unit_link, radius*.89, color, 14)
            else:
                scene.tube(a, b, radius*.66, DARK, 12)
                scene.tube(a+.025*unit_link, b-.020*unit_link, radius, color, 12, radius*.76)
                scene.tube(a+.017*unit_link, a+.025*unit_link, radius*.92, STEEL)
        for i, radius in enumerate([.047, .037, .033, .026, .024, .018], start=1):
            axis = frames[i-1, :3, 2]
            p = q[i]
            depth = radius * .42
            scene.tube(p-depth*axis, p+depth*axis, radius, STEEL, 14)
            for sign in (-1, 1):
                end = p + sign*depth*axis
                scene.tube(end, end + sign*.004*axis, radius*.81, DARK, 14)
                scene.tube(end + sign*.004*axis, end + sign*.006*axis, radius*.38, color, 12)

    p, rotation = q[-1], frames[-1, :3, :3]
    tool_x, tool_y, tool_z = rotation.T
    if not wrist:
        scene.tube(q[-3], p-.036*tool_z, .018, DARK, 12)
        scene.box(p-.034*tool_z, [.077, .047, .025], STEEL, rotation)
        scene.box(p-.021*tool_z, [.069, .043, .007], color, rotation)
    for direction in (-1, 1):
        pos = p + direction*(jaw/2+.006)*tool_x
        scene.box(pos-.005*tool_z, [.012, .020, .040], color if not ghost else contrast(color, .95), rotation)
        scene.box(pos+(.014*tool_z)-direction*.002*tool_x,
                  [.011, .021, .007], DARK, rotation)


class DemoRenderer:
    def __init__(self, data):
        self.data = data
        self.target = data["target"][:, :3, 3]
        self.half_target = (self.target.max(axis=0) + self.target.min(axis=0)) * .5
        self.floor = data["floor_z"]
        self.pick = data["object_before"] is not None
        # Keep every pair at the same scale, with an identical camera for fixed views.
        self.wide_focus = (.43 * self.half_target + np.array([.035, 0., .11]))
        samples = np.concatenate([data[k][:, :, :3, 3].reshape((-1, 3))
                                  for k in ("frames_before", "frames_after", "frames_target")])
        offset = np.array([1., -1., 1.])
        self.wide_direction = unit(offset)
        default = Camera.look(self.wide_focus+offset, self.wide_focus, np.array([0., 0., 1.]), 2, 2, 1)
        centered = samples - self.wide_focus
        self.span = (np.max(np.abs(centered @ default.right))+.07,
                     np.max(np.abs(centered @ default.up))+.05)

    def _camera(self, view, tcp, target, w, h):
        up = np.array([0., 0., 1.])
        if view in ("iso", "overlay"):
            # Framing excludes only the stage border and includes every robot pose.
            scale = min(.47*w/self.span[0], .43*h/self.span[1])
            if view == "overlay":
                scale *= 1.05
            return Camera.look(self.wide_focus+self.wide_direction, self.wide_focus, up, w, h, scale)
        if view == "close":
            offset = np.array([.40, -.69, .42])
            return Camera.look(target + offset, target, up, w, h, min(w/.31, h/.19))
        rotation = tcp[:3, :3]
        p = tcp[:3, 3]
        axis_x, axis_y, axis_z = rotation.T
        center = p - .090*axis_z + .026*axis_y
        return Camera.look(center, p+.022*axis_z, -axis_x, w, h, .84*h, True)

    def __call__(self, key, frame, width, height):
        state, _, view = key.partition("_")
        view = view or "overlay"
        d = self.data
        target = self.target[frame]
        tcp = d["after" if state == "overlay" else state][frame]
        c = self._camera(view, tcp, target, width, height)
        scene = Scene(c)
        stage(scene, self.floor, target, view == "wrist")
        if self.pick:
            draw_station(scene, d["pickup"], blend(DARK, TARGET, .52), self.floor)
            draw_station(scene, d["drop"], TARGET, self.floor, dashed=True)
        if view != "wrist":
            skid_shadow(scene, d["frames_after" if state == "overlay" else f"frames_{state}"][frame],
                        self.floor)
        if view == "overlay":
            for kind, accent in (("before", BEFORE), ("after", AFTER)):
                robot(scene, d[f"frames_{kind}"][frame], blend(DARK, accent, .34),
                      float(d["jaw"][frame]), ghost=True)
        else:
            color = BEFORE if state == "before" else AFTER
            robot(scene, d[f"frames_{state}"][frame], color, float(d["jaw"][frame]), wrist=view=="wrist")
            if self.pick:
                p = d[f"object_{state}"][frame]
                orientation = d.get(f"object_rotation_{state}")
                scene.box(p, np.repeat(d["object_size"], 3), (215, 226, 232),
                          None if orientation is None else orientation[frame])
        scene.finish()

        if view == "overlay":
            ideal = d["frames_target"][frame, :, :3, 3]
            scene.polyline(ideal, blend(DARK, TARGET, .79), 1)
            for p in ideal[1:-1]:
                scene.dot(p, TARGET, 2, hollow=True)

        # Metrology marks are rendered on top, as with a graphics overlay on a camera.
        window = 80 if view in ("iso", "overlay") else 26
        trace_start = max(0, frame-window)
        step = 2
        if view in ("iso", "overlay") and not self.pick:
            scene.polyline(self.target[::step], blend(DARK, TARGET, .43), 1)
        scene.polyline(self.target[trace_start:frame+1:step], TARGET, 2)
        if view in ("wrist", "close"):
            scene.dot(target, TARGET, 7, True)
            for axis in (c.right, c.up):
                scene.polyline([target-axis*.007, target+axis*.007], TARGET, 1)
        else:
            scene.dot(target, TARGET, 5 if view == "overlay" else 4, True)
        states = (("before", BEFORE), ("after", AFTER)) if state == "overlay" else ((state, color),)
        for kind, accent in states:
            actual = d[kind][:, :3, 3]
            scene.polyline(actual[trace_start:frame+1:step], accent, 2)
            scene.polyline([target, actual[frame]], accent)
            scene.dot(actual[frame], accent, 4 if view != "wrist" else 3)
        return Image.fromarray(scene.image)
