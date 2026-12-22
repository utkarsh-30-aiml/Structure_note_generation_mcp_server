"""
image_processor.py — Download, validate, resize, and store images safely.

Provides SSRF protection, deduplication, format validation, and proportional
resizing so that study-notes images are safe, optimised, and locally cached.
"""

from __future__ import annotations

import concurrent.futures
import ipaddress
import logging
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image

from notes_mcp.config import settings
from notes_mcp.schemas import ImageBlock

logger = logging.getLogger(__name__)

# Formats Pillow can open and that we consider safe to embed.
_ALLOWED_PIL_FORMATS: frozenset[str] = frozenset({
    "PNG", "JPEG", "GIF", "WEBP", "BMP",
})

# Maximum number of HTTP redirects we will follow manually.
_MAX_REDIRECTS: int = 5

# HTTP redirect status codes.
_REDIRECT_STATUSES: frozenset[int] = frozenset({301, 302, 303, 307, 308})


# Module-level thread pool for DNS lookups so timeouts do not block executor shutdown
_DNS_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="img_dns")


class ImageProcessor:
    """Download, validate, and store images with SSRF protection."""

    def __init__(
        self,
        assets_dir: Path,
        timeout: int = 15,
        max_size_bytes: int = 10 * 1024 * 1024,
        max_width: int = 1200,
    ) -> None:
        self._assets_dir = assets_dir
        self._timeout = timeout
        self._max_size_bytes = max_size_bytes
        self._max_width = max_width

        # URL → local Path cache for deduplication.
        self._cache: dict[str, Path] = {}
        # Monotonically increasing counter for unique filenames.
        self._index: int = 0

        # Ensure the output directory exists.
        self._assets_dir.mkdir(parents=True, exist_ok=True)
        logger.debug("ImageProcessor initialised — assets_dir=%s", self._assets_dir)

    # ── SSRF protection ────────────────────────────────────────────────

    def _is_url_safe(self, url: str) -> tuple[bool, str]:
        """Return ``(True, "")`` if *url* points to a public HTTP(S) host,
        or ``(False, reason)`` if it should be blocked."""

        try:
            parsed = urlparse(url)
        except Exception as exc:  # noqa: BLE001
            return False, f"Malformed URL: {exc}"

        # Scheme check.
        if parsed.scheme not in ("http", "https"):
            return False, f"Blocked scheme '{parsed.scheme}' — only http/https allowed"

        hostname = parsed.hostname
        if not hostname:
            return False, "URL has no hostname"

        # Fast-path for well-known localhost aliases
        if hostname.lower() in ("localhost", "127.0.0.1", "::1", "ip6-localhost", "ip6-loopback"):
            return False, f"Blocked loopback hostname '{hostname}'"

        # Fast-path for literal IP addresses (no DNS query needed)
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_loopback:
                return False, f"Blocked loopback address {ip}"
            if ip.is_private:
                return False, f"Blocked private address {ip}"
            if ip.is_reserved:
                return False, f"Blocked reserved address {ip}"
            if ip.is_link_local:
                return False, f"Blocked link-local address {ip}"
            if ip.is_multicast:
                return False, f"Blocked multicast address {ip}"
            return True, ""
        except ValueError:
            pass

        # Resolve hostname → IP(s) with strict timeout via module executor
        future = _DNS_EXECUTOR.submit(socket.getaddrinfo, hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        try:
            addr_infos = future.result(timeout=1.5)
        except concurrent.futures.TimeoutError:
            return False, f"DNS resolution timed out for '{hostname}'"
        except Exception as exc:
            return False, f"DNS resolution failed for '{hostname}': {exc}"

        if not addr_infos:
            return False, f"No DNS results for '{hostname}'"

        for family, _, _, _, sockaddr in addr_infos:
            ip_str = sockaddr[0]
            try:
                ip = ipaddress.ip_address(ip_str)
            except ValueError:
                return False, f"Unparseable resolved IP '{ip_str}'"

            if ip.is_loopback:
                return False, f"Blocked loopback address {ip}"
            if ip.is_private:
                return False, f"Blocked private address {ip}"
            if ip.is_reserved:
                return False, f"Blocked reserved address {ip}"
            if ip.is_link_local:
                return False, f"Blocked link-local address {ip}"
            if ip.is_multicast:
                return False, f"Blocked multicast address {ip}"

            # Explicit IPv4 range checks for clarity.
            if isinstance(ip, ipaddress.IPv4Address):
                _blocked_networks = (
                    ipaddress.IPv4Network("127.0.0.0/8"),
                    ipaddress.IPv4Network("10.0.0.0/8"),
                    ipaddress.IPv4Network("172.16.0.0/12"),
                    ipaddress.IPv4Network("192.168.0.0/16"),
                    ipaddress.IPv4Network("169.254.0.0/16"),
                )
                for net in _blocked_networks:
                    if ip in net:
                        return False, f"Blocked address {ip} in {net}"

            # IPv6 loopback ::1
            if isinstance(ip, ipaddress.IPv6Address) and ip == ipaddress.ip_address("::1"):
                return False, "Blocked IPv6 loopback ::1"

        return True, ""

    # ── Filename helpers ───────────────────────────────────────────────

    def _generate_filename(self, url: str, fmt: str, index: int) -> str:
        """Return a safe, unique filename like ``image_001.png``."""

        ext_map: dict[str, str] = {
            "PNG": ".png",
            "JPEG": ".jpg",
            "GIF": ".gif",
            "WEBP": ".webp",
            "BMP": ".bmp",
            "SVG": ".svg",
        }
        ext = ext_map.get(fmt.upper(), ".img")
        # Zero-pad for sorting.
        name = f"image_{index:03d}{ext}"
        # Belt-and-braces: strip anything that could be a path component.
        name = re.sub(r"[^\w.\-]", "_", name)
        return name

    # ── Image validation ───────────────────────────────────────────────

    @staticmethod
    def _validate_image(data: bytes) -> tuple[bool, str]:
        """Validate raw image bytes using Pillow.

        Returns ``(True, detected_format)`` on success or
        ``(False, error_message)`` on failure.
        """

        try:
            img = Image.open(__import__("io").BytesIO(data))
            img.verify()  # Checks for corruption without fully decoding.
        except Exception as exc:  # noqa: BLE001
            return False, f"Pillow could not verify image: {exc}"

        detected: str = img.format or "UNKNOWN"
        if detected.upper() not in _ALLOWED_PIL_FORMATS:
            return False, f"Image format '{detected}' is not in the allowed set"

        return True, detected.upper()

    # ── Resize ─────────────────────────────────────────────────────────

    def _resize_if_needed(self, img_path: Path) -> None:
        """Resize the image at *img_path* in-place if its width exceeds
        ``max_width``, preserving the aspect ratio."""

        try:
            with Image.open(img_path) as img:
                width, height = img.size
                if width <= self._max_width:
                    return
                ratio = self._max_width / width
                new_height = int(height * ratio)
                resized = img.resize(
                    (self._max_width, new_height),
                    Image.LANCZOS,
                )
                resized.save(img_path)
                logger.info(
                    "Resized %s from %dx%d → %dx%d",
                    img_path.name, width, height, self._max_width, new_height,
                )
        except Exception:
            logger.exception("Failed to resize %s", img_path)

    # ── Single-image download ──────────────────────────────────────────

    async def download_image(
        self,
        image_url: str,
        source_id: str | None = None,
    ) -> tuple[Path | None, list[str]]:
        """Download, validate, and store a single image.

        Returns ``(local_path, warnings)`` where *local_path* is ``None``
        when the image could not be processed.
        """

        warnings: list[str] = []

        # ── Deduplication ──────────────────────────────────────────────
        if image_url in self._cache:
            logger.debug("Cache hit for %s", image_url)
            return self._cache[image_url], warnings

        # ── SSRF check on the original URL ─────────────────────────────
        safe, reason = self._is_url_safe(image_url)
        if not safe:
            msg = f"Blocked image URL '{image_url}': {reason}"
            logger.warning(msg)
            warnings.append(msg)
            return None, warnings

        # ── Download with manual redirect following ────────────────────
        current_url: str = image_url
        data: bytes | None = None

        try:
            async with httpx.AsyncClient(
                follow_redirects=False,
                timeout=httpx.Timeout(self._timeout),
            ) as client:
                for hop in range(_MAX_REDIRECTS + 1):
                    response = await client.get(current_url)

                    if response.status_code in _REDIRECT_STATUSES:
                        location = response.headers.get("location")
                        if not location:
                            msg = f"Redirect from '{current_url}' had no Location header"
                            warnings.append(msg)
                            logger.warning(msg)
                            return None, warnings

                        # Resolve relative redirects.
                        next_url = str(response.url.join(location))

                        # Safety-check each hop.
                        safe, reason = self._is_url_safe(next_url)
                        if not safe:
                            msg = (
                                f"Redirect hop {hop + 1} to '{next_url}' blocked: {reason}"
                            )
                            warnings.append(msg)
                            logger.warning(msg)
                            return None, warnings

                        logger.debug("Following redirect %d → %s", hop + 1, next_url)
                        current_url = next_url
                        continue

                    # Non-redirect response.
                    if response.status_code != 200:
                        msg = (
                            f"HTTP {response.status_code} fetching '{current_url}'"
                        )
                        warnings.append(msg)
                        logger.warning(msg)
                        return None, warnings

                    # Check Content-Length *before* reading body (may not be
                    # present, in which case we skip the check).
                    cl_header = response.headers.get("content-length")
                    if cl_header is not None:
                        try:
                            content_length = int(cl_header)
                        except ValueError:
                            content_length = 0
                        if content_length > self._max_size_bytes:
                            msg = (
                                f"Image at '{current_url}' too large "
                                f"({content_length} bytes > {self._max_size_bytes})"
                            )
                            warnings.append(msg)
                            logger.warning(msg)
                            return None, warnings

                    data = response.content
                    break
                else:
                    msg = f"Too many redirects (>{_MAX_REDIRECTS}) for '{image_url}'"
                    warnings.append(msg)
                    logger.warning(msg)
                    return None, warnings

        except httpx.TimeoutException:
            msg = f"Timeout downloading '{image_url}' after {self._timeout}s"
            warnings.append(msg)
            logger.warning(msg)
            return None, warnings
        except httpx.HTTPError as exc:
            msg = f"HTTP error downloading '{image_url}': {exc}"
            warnings.append(msg)
            logger.warning(msg)
            return None, warnings
        except Exception as exc:  # noqa: BLE001
            msg = f"Unexpected error downloading '{image_url}': {exc}"
            warnings.append(msg)
            logger.exception(msg)
            return None, warnings

        if data is None:
            msg = f"No data received for '{image_url}'"
            warnings.append(msg)
            return None, warnings

        # ── Size guard (actual bytes) ──────────────────────────────────
        if len(data) > self._max_size_bytes:
            msg = (
                f"Downloaded image '{image_url}' exceeds max size "
                f"({len(data)} > {self._max_size_bytes})"
            )
            warnings.append(msg)
            logger.warning(msg)
            return None, warnings

        # ── SVG special handling ───────────────────────────────────────
        content_type = ""
        try:
            # Use the last response's content-type if available.
            content_type = response.headers.get("content-type", "")  # type: ignore[possibly-undefined]
        except Exception:  # noqa: BLE001
            pass

        is_svg = "svg" in content_type.lower()

        if is_svg:
            fmt = "SVG"
        else:
            # ── Validate raster image ──────────────────────────────────
            valid, fmt = self._validate_image(data)
            if not valid:
                msg = f"Image validation failed for '{image_url}': {fmt}"
                warnings.append(msg)
                logger.warning(msg)
                return None, warnings

        # ── Save to disk ───────────────────────────────────────────────
        self._index += 1
        filename = self._generate_filename(image_url, fmt, self._index)
        local_path = self._assets_dir / filename

        try:
            local_path.write_bytes(data)
        except OSError as exc:
            msg = f"Failed to write image file '{local_path}': {exc}"
            warnings.append(msg)
            logger.error(msg)
            return None, warnings

        # ── Resize raster images if too wide ───────────────────────────
        if not is_svg:
            self._resize_if_needed(local_path)

        # ── Cache and return ───────────────────────────────────────────
        self._cache[image_url] = local_path
        logger.info(
            "Saved image %s → %s (source_id=%s)",
            image_url, local_path.name, source_id,
        )
        return local_path, warnings

    # ── Batch processing ───────────────────────────────────────────────

    async def process_images(
        self,
        images: list[ImageBlock],
    ) -> dict[str, str]:
        """Download and process every :class:`ImageBlock` in the list.

        Returns a mapping ``{original_url: local_relative_path}`` for
        every image that was successfully processed.  Individual failures
        are logged as warnings but do **not** prevent other images from
        being processed.
        """

        url_map: dict[str, str] = {}

        for img_block in images:
            url = img_block.image_url
            local_path, img_warnings = await self.download_image(
                url,
                source_id=img_block.source_id,
            )

            for w in img_warnings:
                logger.warning("Image '%s': %s", url, w)

            if local_path is not None:
                # Store path relative to the assets directory.
                try:
                    rel = local_path.relative_to(self._assets_dir)
                except ValueError:
                    rel = local_path
                url_map[url] = str(rel)

        logger.info(
            "Processed %d/%d images successfully",
            len(url_map),
            len(images),
        )
        return url_map
