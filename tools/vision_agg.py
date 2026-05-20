def img2base64(image_path, bbox=None, crop=False):
    return "mock-base64", 1000, 1000


def get_webInfo(b64):
    return f"mock-webinfo:{b64[:8]}"


def extWebInfo(info, h, w, scale, full_image, position=None):
    return f"{info}|h={h}|w={w}|full={full_image}|pos={position}"


def get_9_position(point):
    return "center"

