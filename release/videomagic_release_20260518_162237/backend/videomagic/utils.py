import ipaddress
import struct
from pathlib import Path
from urllib.parse import urlparse

from fastapi import Request


def safe_suffix(filename: str) -> str:
    return Path(filename).suffix.lower()


def is_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def is_probably_public_url(url: str) -> bool:
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        return False

    if hostname in {"localhost", "127.0.0.1", "::1"}:
        return False
    if hostname.endswith(".localhost") or hostname.endswith(".local"):
        return False

    try:
        ip = ipaddress.ip_address(hostname)
        return bool(ip.is_global)
    except ValueError:
        # Domain names are not guaranteed to be reachable, but at least avoid single-label intranet hosts.
        return "." in hostname


def build_public_file_url(request: Request, rel_path: str, configured_base: str = "") -> str:
    base = configured_base.rstrip("/") if configured_base else str(request.base_url).rstrip("/")
    return f"{base}{rel_path}"


def parse_mp4_duration_seconds(file_path: Path) -> float:
    """
    Parse MP4 duration from moov/mvhd box.
    Supports version 0 and 1 mvhd headers.
    """
    data = file_path.read_bytes()
    total = len(data)
    offset = 0

    while offset + 8 <= total:
        size = struct.unpack(">I", data[offset : offset + 4])[0]
        typ = data[offset + 4 : offset + 8]
        header = 8
        if size == 1:
            if offset + 16 > total:
                break
            size = struct.unpack(">Q", data[offset + 8 : offset + 16])[0]
            header = 16
        elif size == 0:
            size = total - offset

        if size < header or offset + size > total:
            break

        if typ == b"moov":
            moov_start = offset + header
            moov_end = offset + size
            inner = moov_start
            while inner + 8 <= moov_end:
                child_size = struct.unpack(">I", data[inner : inner + 4])[0]
                child_typ = data[inner + 4 : inner + 8]
                child_header = 8
                if child_size == 1:
                    if inner + 16 > moov_end:
                        break
                    child_size = struct.unpack(">Q", data[inner + 8 : inner + 16])[0]
                    child_header = 16
                elif child_size == 0:
                    child_size = moov_end - inner

                if child_size < child_header or inner + child_size > moov_end:
                    break

                if child_typ == b"mvhd":
                    mvhd_start = inner + child_header
                    version = data[mvhd_start]
                    if version == 0:
                        timescale = struct.unpack(">I", data[mvhd_start + 12 : mvhd_start + 16])[0]
                        duration = struct.unpack(">I", data[mvhd_start + 16 : mvhd_start + 20])[0]
                    else:
                        timescale = struct.unpack(">I", data[mvhd_start + 20 : mvhd_start + 24])[0]
                        duration = struct.unpack(">Q", data[mvhd_start + 24 : mvhd_start + 32])[0]
                    if timescale <= 0:
                        raise ValueError("invalid mp4 timescale")
                    return float(duration) / float(timescale)

                inner += child_size

        offset += size

    raise ValueError("无法解析 MP4 时长，请更换视频或检查文件格式")
