"""Douyin support through its public share page.

yt-dlp's own Douyin extractor needs fresh browser cookies. The share page that
Douyin serves to phones carries the same video data without any, so this
extractor is registered ahead of the built-in one. Import only after core.load().
"""

from __future__ import annotations

from typing import Any

from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import ExtractorError, int_or_none, traverse_obj, update_url_query

from .i18n import tr

MOBILE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
                  "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
}
RATIOS = (540, 720, 1080)


class DouyinShareIE(InfoExtractor):
    # v.douyin.com short links redirect here through yt-dlp's generic extractor.
    _VALID_URL = (
        r"https?://(?:(?:www|m)\.)?(?:ies)?douyin\.com/"
        r"(?:(?:share/)?video/|[^#]*[?&](?:modal_id|vid)=)(?P<id>\d+)"
    )

    def _real_extract(self, url: str) -> dict[str, Any]:
        video_id = self._match_id(url)
        webpage = self._download_webpage(
            f"https://www.iesdouyin.com/share/video/{video_id}/", video_id, headers=MOBILE_HEADERS)
        data = self._search_json(r"window\._ROUTER_DATA\s*=", webpage, "share data", video_id)
        result = traverse_obj(data, ("loaderData", ..., "videoInfoRes", {dict}), get_all=False) or {}
        item = traverse_obj(result, ("item_list", 0, {dict}))
        if not item:
            reason = traverse_obj(result, ("filter_list", 0, "filter_reason", {str})) or "unavailable"
            raise ExtractorError(tr("抖音沒有提供這部影片（{reason}）", reason=reason), expected=True)
        if item.get("images"):
            raise ExtractorError(tr("這是抖音圖文作品，不是影片"), expected=True)

        return {
            "id": video_id,
            "title": " ".join((item.get("desc") or "").split()) or f"douyin_{video_id}",
            "uploader": traverse_obj(item, ("author", "nickname", {str})),
            "duration": int_or_none(traverse_obj(item, ("video", "duration")), scale=1000),
            "webpage_url": f"https://www.douyin.com/video/{video_id}",
            "formats": self._formats(item["video"], video_id),
        }

    def _formats(self, video: dict[str, Any], video_id: str) -> list[dict[str, Any]]:
        play_url = traverse_obj(video, ("play_addr", "url_list", 0, {str}))
        width, height = int_or_none(video.get("width")), int_or_none(video.get("height"))
        formats: dict[int | None, dict[str, Any]] = {}
        for ratio in RATIOS if play_url else ():
            url = update_url_query(play_url, {"ratio": f"{ratio}p"})
            # One-byte GET, because some of Douyin's CDN hosts answer HEAD with 404.
            response = self._request_webpage(
                url, video_id, f"Checking {ratio}p", headers=MOBILE_HEADERS | {"Range": "bytes=0-0"}, fatal=False)
            if not response:
                continue
            response.close()
            # A missing ratio silently returns the default (low) file; its size gives it away.
            size = int_or_none((response.headers.get("Content-Range") or "").rpartition("/")[2])
            if size in formats:
                continue
            scale = min(1.0, ratio / min(width, height)) if width and height else None
            formats[size] = {
                "format_id": f"{ratio}p",
                "url": url,
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "mp4a",
                "width": round(width * scale) if scale else None,
                "height": round(height * scale) if scale else ratio,
                "filesize": size,
                "http_headers": MOBILE_HEADERS,
            }
        if not formats:
            raise ExtractorError(tr("抖音沒有提供這部影片（{reason}）", reason="no video"), expected=True)
        return list(formats.values())
