"""
CARLA Video Recorder: 录制仿真画面

功能：
- 从主车视角摄像头捕获图像
- 支持多种视角：主车前视、鸟瞰图、第三人称
- 保存为视频文件或关键帧图片
- 可选择性保存（每N帧保存一帧以减少存储）
"""
import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any, Optional, List
from datetime import datetime

logger = logging.getLogger("driveforge.recorder")

# 录制输出目录
RECORDINGS_DIR = os.getenv("RECORDINGS_DIR", "recordings")

# 确保目录存在
Path(RECORDINGS_DIR).mkdir(parents=True, exist_ok=True)


class VideoRecorder:
    """CARLA 仿真视频录制器"""
    
    # 摄像头配置
    CAMERA_CONFIGS = {
        "front": {
            "type": "sensor.camera.rgb",
            "x": 2.0, "y": 0.0, "z": 1.4,
            "pitch": 0, "yaw": 0, "roll": 0,
            "fov": 90,
            "width": 1280, "height": 720,
        },
        "bird_eye": {
            "type": "sensor.camera.rgb",
            "x": 0.0, "y": 0.0, "z": 50.0,
            "pitch": -90, "yaw": 0, "roll": 0,
            "fov": 90,
            "width": 800, "height": 800,
        },
        "third_person": {
            "type": "sensor.camera.rgb",
            "x": -8.0, "y": 0.0, "z": 5.0,
            "pitch": -15, "yaw": 0, "roll": 0,
            "fov": 90,
            "width": 1280, "height": 720,
        },
    }
    
    def __init__(
        self,
        world,
        vehicle,
        run_id: int,
        views: List[str] = None,
        fps: int = 10,
        save_video: bool = True,
        save_frames: bool = False,
        frame_interval: int = 5,
    ):
        """
        初始化录制器
        
        Args:
            world: CARLA world 对象
            vehicle: 主车 actor
            run_id: 运行记录 ID，用于命名文件
            views: 要录制的视角列表，默认 ["front", "third_person"]
            fps: 视频帧率
            save_video: 是否保存视频
            save_frames: 是否保存关键帧图片
            frame_interval: 保存图片的帧间隔
        """
        self.world = world
        self.vehicle = vehicle
        self.run_id = run_id
        self.views = views or ["front", "third_person"]
        self.fps = fps
        self.save_video = save_video
        self.save_frames = save_frames
        self.frame_interval = frame_interval
        
        self.cameras = {}
        self.frame_queues = {}
        self.frame_counts = {}
        self.recording = False
        self.output_dir = Path(RECORDINGS_DIR) / f"run_{run_id}"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 视频写入器（如果需要）
        self.video_writers = {}
        
        logger.info(f"VideoRecorder initialized: run_id={run_id}, views={self.views}")

    def _get_fourcc(self):
        """优先返回浏览器兼容的 H.264 fourcc，否则返回 mp4v"""
        import cv2
        for codec in ('avc1', 'H264', 'X264'):
            try:
                fourcc = cv2.VideoWriter_fourcc(*codec)
                if fourcc != -1:
                    return fourcc
            except Exception:
                pass
        return cv2.VideoWriter_fourcc(*'mp4v')
    
    def setup_cameras(self):
        """设置所有摄像头"""
        try:
            import carla
        except ImportError:
            logger.error("carla package not installed")
            return False
        
        blueprint_library = self.world.get_blueprint_library()
        
        for view_name in self.views:
            if view_name not in self.CAMERA_CONFIGS:
                logger.warning(f"Unknown view: {view_name}, skipping")
                continue
            
            config = self.CAMERA_CONFIGS[view_name]
            
            # 创建摄像头 blueprint
            camera_bp = blueprint_library.find(config["type"])
            camera_bp.set_attribute("image_size_x", str(config["width"]))
            camera_bp.set_attribute("image_size_y", str(config["height"]))
            camera_bp.set_attribute("fov", str(config["fov"]))
            
            # 设置位置和朝向
            camera_transform = carla.Transform(
                carla.Location(x=config["x"], y=config["y"], z=config["z"]),
                carla.Rotation(pitch=config["pitch"], yaw=config["yaw"], roll=config["roll"])
            )
            
            # 生成摄像头并附加到车辆
            try:
                camera = self.world.spawn_actor(
                    camera_bp,
                    camera_transform,
                    attach_to=self.vehicle
                )
                self.cameras[view_name] = camera
                self.frame_queues[view_name] = queue.Queue(maxsize=30)
                self.frame_counts[view_name] = 0
                
                # 设置回调
                camera.listen(lambda image, vn=view_name: self._on_image(image, vn))
                
                logger.info(f"  Camera '{view_name}' attached: {config['width']}x{config['height']}")
            except Exception as e:
                logger.error(f"  Failed to create camera '{view_name}': {e}")
        
        return len(self.cameras) > 0
    
    def _on_image(self, image, view_name: str):
        """摄像头图像回调"""
        if not self.recording:
            return
        
        self.frame_counts[view_name] += 1
        
        # 根据帧间隔决定是否处理
        if self.frame_counts[view_name] % self.frame_interval != 0:
            return
        
        try:
            # 不阻塞，如果队列满了就丢弃
            self.frame_queues[view_name].put_nowait({
                "frame": image,
                "frame_number": self.frame_counts[view_name],
                "timestamp": image.timestamp,
            })
        except queue.Full:
            pass
    
    def start_recording(self):
        """开始录制"""
        self.recording = True
        
        # 如果保存视频，初始化视频写入器
        if self.save_video:
            self._init_video_writers()
        
        logger.info("Recording started")
    
    def _init_video_writers(self):
        """初始化视频写入器"""
        try:
            import cv2
        except ImportError:
            logger.warning("cv2 not installed, video saving disabled")
            self.save_video = False
            return
        
        for view_name in self.cameras:
            config = self.CAMERA_CONFIGS[view_name]
            video_path = self.output_dir / f"{view_name}.mp4"
            # 优先使用 H.264 (avc1) 以兼容浏览器播放；不可用时回退到 mp4v
            fourcc = self._get_fourcc()
            writer = cv2.VideoWriter(
                str(video_path),
                fourcc,
                self.fps,
                (config["width"], config["height"])
            )
            if not writer.isOpened():
                fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                writer = cv2.VideoWriter(
                    str(video_path), fourcc, self.fps,
                    (config["width"], config["height"]))
            self.video_writers[view_name] = writer
            logger.info(f"  Video writer created: {video_path}")
    
    def process_frames(self):
        """处理队列中的帧（在主循环中调用）"""
        try:
            import numpy as np
        except ImportError:
            return
        
        try:
            import cv2
            has_cv2 = True
        except ImportError:
            has_cv2 = False
        
        for view_name, q in self.frame_queues.items():
            while not q.empty():
                try:
                    data = q.get_nowait()
                    image = data["frame"]
                    frame_num = data["frame_number"]
                    
                    # 转换为 numpy 数组
                    array = np.frombuffer(image.raw_data, dtype=np.uint8)
                    array = array.reshape((image.height, image.width, 4))
                    array = array[:, :, :3]  # 去掉 alpha 通道
                    
                    # 保存帧图片
                    if self.save_frames and has_cv2:
                        frame_path = self.output_dir / f"{view_name}_frame_{frame_num:06d}.jpg"
                        cv2.imwrite(str(frame_path), array)
                    
                    # 写入视频
                    if self.save_video and view_name in self.video_writers:
                        self.video_writers[view_name].write(array)
                        
                except queue.Empty:
                    break
                except Exception as e:
                    logger.debug(f"Frame processing error: {e}")
    
    def stop_recording(self) -> dict:
        """
        停止录制并返回录制结果
        
        Returns:
            dict with video_paths, frame_count, duration
        """
        self.recording = False
        
        # 处理剩余帧
        self.process_frames()
        
        # 关闭视频写入器
        video_paths = {}
        for view_name, writer in self.video_writers.items():
            try:
                writer.release()
                video_path = self.output_dir / f"{view_name}.mp4"
                if video_path.exists():
                    video_paths[view_name] = str(video_path)
            except Exception as e:
                logger.error(f"Error closing video writer for {view_name}: {e}")
        
        # 统计
        total_frames = sum(self.frame_counts.values())
        
        result = {
            "video_paths": video_paths,
            "frame_counts": dict(self.frame_counts),
            "total_frames": total_frames,
            "output_dir": str(self.output_dir),
        }
        
        logger.info(f"Recording stopped: {total_frames} frames captured")
        return result
    
    def cleanup(self):
        """清理摄像头资源"""
        for view_name, camera in self.cameras.items():
            try:
                camera.stop()
            except Exception:
                pass
            try:
                camera.destroy()
            except Exception as e:
                logger.debug(f"Camera cleanup error for {view_name}: {e}")
        
        self.cameras.clear()
        logger.debug("Cameras cleaned up")


def get_recording_files(run_id: int) -> dict:
    """
    获取指定运行记录的录制文件
    
    Returns:
        dict with video_paths, frame_paths, thumbnail
    """
    output_dir = Path(RECORDINGS_DIR) / f"run_{run_id}"
    
    if not output_dir.exists():
        return {"exists": False, "run_id": run_id}
    
    result = {
        "exists": True,
        "run_id": run_id,
        "output_dir": str(output_dir),
        "videos": {},
        "frames": [],
        "thumbnail": None,
    }
    
    # 查找视频文件
    for video_file in output_dir.glob("*.mp4"):
        view_name = video_file.stem
        result["videos"][view_name] = str(video_file)
    
    # 查找帧图片（只返回前几张作为预览）
    frame_files = sorted(output_dir.glob("*_frame_*.jpg"))[:10]
    result["frames"] = [str(f) for f in frame_files]
    
    # 缩略图（第一张图片）
    if frame_files:
        result["thumbnail"] = str(frame_files[0])
    elif result["videos"]:
        # 如果没有帧图片但有视频，可以从视频提取
        result["thumbnail"] = None
    
    return result


def create_thumbnail_from_video(video_path: str, output_path: str = None) -> Optional[str]:
    """从视频创建缩略图"""
    try:
        import cv2
    except ImportError:
        return None
    
    if not Path(video_path).exists():
        return None
    
    cap = cv2.VideoCapture(video_path)
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        return None
    
    if output_path is None:
        output_path = str(Path(video_path).with_suffix('.thumb.jpg'))
    
    # 缩小尺寸
    height, width = frame.shape[:2]
    new_width = 320
    new_height = int(height * new_width / width)
    thumbnail = cv2.resize(frame, (new_width, new_height))
    
    cv2.imwrite(output_path, thumbnail)
    return output_path
