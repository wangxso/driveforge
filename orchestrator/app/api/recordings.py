"""
Recordings API: 仿真录制文件访问接口
"""
import logging
import os
import subprocess
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse

logger = logging.getLogger("driveforge.api.recordings")

router = APIRouter()

# 录制文件目录
RECORDINGS_DIR = os.getenv("RECORDINGS_DIR", "recordings")


@router.get("/{run_id}")
def get_recording_info(run_id: int):
    """
    获取指定运行记录的录制信息
    """
    output_dir = Path(RECORDINGS_DIR) / f"run_{run_id}"
    
    if not output_dir.exists():
        return JSONResponse(content={
            "exists": False,
            "run_id": run_id,
            "message": "No recording found for this run"
        })
    
    result = {
        "exists": True,
        "run_id": run_id,
        "output_dir": str(output_dir),
        "videos": {},
        "frames": [],
        "thumbnail": None,
    }
    
    # 查找视频文件（排除已转换的 _web 版本）
    for video_file in output_dir.glob("*.mp4"):
        view_name = video_file.stem
        if view_name.endswith("_web"):
            continue
        # 网页播放使用 format=web 以获取 H.264 转换版
        result["videos"][view_name] = f"/api/recordings/{run_id}/video/{view_name}"
        
        # 获取视频文件大小
        try:
            size_mb = video_file.stat().st_size / (1024 * 1024)
            result["videos"][view_name + "_size_mb"] = round(size_mb, 2)
        except Exception:
            pass
    
    # 查找帧图片（只返回前10张作为预览）
    frame_files = sorted(output_dir.glob("*_frame_*.jpg"))[:10]
    result["frames"] = [
        f"/api/recordings/{run_id}/frame/{f.name}"
        for f in frame_files
    ]
    
    # 缩略图
    thumb_files = list(output_dir.glob("*.thumb.jpg"))
    if thumb_files:
        result["thumbnail"] = f"/api/recordings/{run_id}/thumbnail"
    elif frame_files:
        result["thumbnail"] = result["frames"][0]
    elif result["videos"]:
        # 如果有视频但没有缩略图，尝试生成
        first_video = list(output_dir.glob("*.mp4"))[0]
        try:
            from carla_runner.video_recorder import create_thumbnail_from_video
            thumb_path = create_thumbnail_from_video(str(first_video))
            if thumb_path:
                result["thumbnail"] = f"/api/recordings/{run_id}/thumbnail"
        except Exception as e:
            logger.warning(f"Failed to create thumbnail: {e}")
    
    logger.info(f"Recording info for run {run_id}: {len(result['videos'])} videos, {len(result['frames'])} frames")
    return result


def _ensure_web_video(source_path: Path, web_path: Path) -> bool:
    """用 ffmpeg 将 mp4v 转为 H.264，便于浏览器播放。成功返回 True。"""
    source_path = source_path.resolve()
    web_path = web_path.resolve()
    if web_path.exists():
        return True
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(source_path),
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(web_path),
            ],
            capture_output=True,
            timeout=120,
            cwd=str(source_path.parent),
        )
        if result.returncode != 0:
            logger.warning(f"ffmpeg exit {result.returncode}: {result.stderr.decode(errors='ignore')[:500]}")
            return False
        if not web_path.exists():
            return False
        logger.info(f"Converted to web format: {web_path.name}")
        return True
    except FileNotFoundError:
        logger.warning("ffmpeg not found. Install with: apt install ffmpeg")
        return False
    except subprocess.TimeoutExpired:
        logger.warning("ffmpeg conversion timeout")
        if web_path.exists():
            try:
                web_path.unlink()
            except Exception:
                pass
        return False


@router.get("/{run_id}/video/{view_name}")
def get_video(
    run_id: int,
    view_name: str,
    fmt: str = Query(None, alias="format", description="web=返回 H.264 转换版以便浏览器播放"),
):
    """
    获取视频文件，支持 Range 请求以便浏览器流式播放。
    ?format=web 时返回 H.264 版本（mp4v 在浏览器中兼容性差，会先转换再缓存）。
    """
    output_dir = Path(RECORDINGS_DIR) / f"run_{run_id}"
    source_path = output_dir / f"{view_name}.mp4"
    if not source_path.exists():
        raise HTTPException(status_code=404, detail=f"Video not found: {view_name}")

    if fmt == "web":
        web_path = output_dir / f"{view_name}_web.mp4"
        if _ensure_web_video(source_path, web_path):
            return FileResponse(
                path=str(web_path),
                media_type="video/mp4",
                filename=f"run_{run_id}_{view_name}.mp4",
                headers={"Accept-Ranges": "bytes"},
            )
        # 转换失败：不返回原文件（浏览器无法播 mp4v），返回 503 并带下载链接
        raise HTTPException(
            status_code=503,
            detail="Web format conversion unavailable (install ffmpeg on server for browser playback).",
            headers={"X-Download-Url": f"/api/recordings/{run_id}/video/{view_name}"},
        )
    path_to_serve = source_path
    return FileResponse(
        path=str(path_to_serve),
        media_type="video/mp4",
        filename=f"run_{run_id}_{view_name}.mp4",
        headers={"Accept-Ranges": "bytes"},
    )


@router.get("/{run_id}/frame/{filename}")
def get_frame(run_id: int, filename: str):
    """
    获取帧图片
    """
    # 安全检查：防止路径遍历
    if ".." in filename or "/" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    
    frame_path = Path(RECORDINGS_DIR) / f"run_{run_id}" / filename
    
    if not frame_path.exists():
        raise HTTPException(status_code=404, detail=f"Frame not found: {filename}")
    
    return FileResponse(
        path=str(frame_path),
        media_type="image/jpeg",
        filename=filename
    )


@router.get("/{run_id}/thumbnail")
def get_thumbnail(run_id: int):
    """
    获取缩略图
    """
    output_dir = Path(RECORDINGS_DIR) / f"run_{run_id}"
    
    if not output_dir.exists():
        raise HTTPException(status_code=404, detail="Recording not found")
    
    # 优先查找已生成的缩略图
    thumb_files = list(output_dir.glob("*.thumb.jpg"))
    if thumb_files:
        return FileResponse(
            path=str(thumb_files[0]),
            media_type="image/jpeg",
            filename=f"run_{run_id}_thumb.jpg"
        )
    
    # 查找帧图片
    frame_files = sorted(output_dir.glob("*_frame_*.jpg"))
    if frame_files:
        return FileResponse(
            path=str(frame_files[0]),
            media_type="image/jpeg",
            filename=f"run_{run_id}_thumb.jpg"
        )
    
    # 尝试从视频生成
    video_files = list(output_dir.glob("*.mp4"))
    if video_files:
        try:
            from carla_runner.video_recorder import create_thumbnail_from_video
            thumb_path = create_thumbnail_from_video(str(video_files[0]))
            if thumb_path and Path(thumb_path).exists():
                return FileResponse(
                    path=thumb_path,
                    media_type="image/jpeg",
                    filename=f"run_{run_id}_thumb.jpg"
                )
        except Exception as e:
            logger.warning(f"Failed to create thumbnail: {e}")
    
    raise HTTPException(status_code=404, detail="No thumbnail available")


@router.delete("/{run_id}")
def delete_recording(run_id: int):
    """
    删除指定运行记录的所有录制文件
    """
    import shutil
    
    output_dir = Path(RECORDINGS_DIR) / f"run_{run_id}"
    
    if not output_dir.exists():
        return {"deleted": False, "message": "Recording not found"}
    
    try:
        shutil.rmtree(output_dir)
        logger.info(f"Deleted recording for run {run_id}")
        return {"deleted": True, "run_id": run_id}
    except Exception as e:
        logger.error(f"Failed to delete recording for run {run_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete: {e}")


@router.get("/")
def list_recordings(limit: int = 50):
    """
    列出所有录制记录
    """
    recordings_path = Path(RECORDINGS_DIR)
    
    if not recordings_path.exists():
        return {"recordings": [], "total": 0}
    
    recordings = []
    for run_dir in sorted(recordings_path.glob("run_*"), reverse=True)[:limit]:
        try:
            run_id = int(run_dir.name.replace("run_", ""))
            
            # 统计文件
            videos = list(run_dir.glob("*.mp4"))
            frames = list(run_dir.glob("*_frame_*.jpg"))
            
            # 计算总大小
            total_size = sum(f.stat().st_size for f in run_dir.iterdir() if f.is_file())
            
            recordings.append({
                "run_id": run_id,
                "video_count": len(videos),
                "frame_count": len(frames),
                "size_mb": round(total_size / (1024 * 1024), 2),
                "has_thumbnail": bool(list(run_dir.glob("*.thumb.jpg")) or frames),
            })
        except Exception as e:
            logger.warning(f"Error processing {run_dir}: {e}")
    
    return {
        "recordings": recordings,
        "total": len(recordings),
    }
