from __future__ import annotations

from typing import Any, Dict

import httpx
from fastapi import HTTPException

from videomagic.config import Settings


class DashScopeClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _headers(self, *, async_mode: bool) -> Dict[str, str]:
        if not self.settings.api_key:
            raise HTTPException(status_code=500, detail="DASHSCOPE_API_KEY 未配置")

        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        if async_mode:
            headers["X-DashScope-Async"] = "enable"
        return headers

    async def create_task(self, image_url: str, video_url: str, mode: str, watermark: bool) -> Dict[str, Any]:
        payload = {
            "model": self.settings.model_name,
            "input": {
                "image_url": image_url,
                "video_url": video_url,
                "watermark": watermark,
            },
            "parameters": {
                "mode": mode,
            },
        }

        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(
                self.settings.create_task_url,
                headers=self._headers(async_mode=True),
                json=payload,
            )

        data = response.json() if response.content else {}
        if response.status_code >= 400:
            code = str(data.get("code", ""))
            message = str(data.get("message", ""))
            if code == "InvalidParameter.DataInspection" and "Unable to download the media resource" in message:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "code": code,
                        "message": "DashScope 无法下载输入媒体文件。请确认 image_url / video_url 为公网可访问链接。",
                        "hint": "若你在本机运行，请设置 PUBLIC_BASE_URL 为外网域名，或改为直接使用 OSS/CDN 的公网文件链接。",
                        "raw": data,
                    },
                )
            raise HTTPException(status_code=response.status_code, detail=data)
        return data

    async def query_task(self, task_id: str) -> Dict[str, Any]:
        url = self.settings.query_task_url_template.format(task_id=task_id)
        async with httpx.AsyncClient(timeout=60) as client:
            headers = {"Authorization": self._headers(async_mode=False)["Authorization"]}
            response = await client.get(url, headers=headers)

        data = response.json() if response.content else {}
        if response.status_code >= 400:
            raise HTTPException(status_code=response.status_code, detail=data)
        return data

    async def download_video(self, video_url: str) -> bytes:
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                response = await client.get(video_url)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"下载异常: {exc}") from exc

        if response.status_code >= 400:
            raise HTTPException(status_code=response.status_code, detail=f"下载失败: {response.text[:300]}")
        return response.content
