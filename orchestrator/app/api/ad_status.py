"""
AD System Status API - Check connection status to autonomous driving systems.
"""
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger("driveforge.api.ad_status")

router = APIRouter()


class ADCheckRequest(BaseModel):
    """Request for checking AD system connection."""
    ad_system: str = "apollo"  # apollo, autoware, autopilot
    # Apollo settings
    dreamview_host: str = "localhost"
    dreamview_port: int = 8888
    cyber_master_ip: str = "localhost"
    # Autoware settings
    ros_domain_id: int = 0


class ADCheckResponse(BaseModel):
    """Response with AD system status."""
    ad_system: str
    overall_status: str  # connected, partial, disconnected
    details: Dict[str, Any]
    recommendations: list


@router.post("/check", response_model=ADCheckResponse)
def check_ad_connection(request: ADCheckRequest):
    """
    检查自动驾驶系统连接状态。
    
    支持的系统：
    - apollo: 检查 Dreamview, Cyber RT, 进程状态
    - autoware: 检查 ROS 2 节点状态
    - autopilot: 始终返回 connected（CARLA 内置）
    """
    logger.info(f"Checking AD system: {request.ad_system}")
    
    if request.ad_system.lower() == "apollo":
        return _check_apollo(request)
    elif request.ad_system.lower() == "autoware":
        return _check_autoware(request)
    elif request.ad_system.lower() == "autopilot":
        return ADCheckResponse(
            ad_system="autopilot",
            overall_status="connected",
            details={
                "message": "CARLA Autopilot 使用内置 Traffic Manager，无需外部连接",
                "ready": True,
            },
            recommendations=[],
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unknown AD system: {request.ad_system}")


def _check_apollo(request: ADCheckRequest) -> ADCheckResponse:
    """Check Apollo connection status."""
    try:
        from carla_runner.ad_bridge.apollo_bridge import ApolloConnectionChecker
        
        checker = ApolloConnectionChecker()
        result = checker.check_all(
            dreamview_host=request.dreamview_host,
            dreamview_port=request.dreamview_port,
            cyber_ip=request.cyber_master_ip,
        )
        
        return ADCheckResponse(
            ad_system="apollo",
            overall_status=result["overall_status"],
            details={
                "dreamview": result["dreamview"],
                "cyber_rt": result["cyber_rt"],
                "ports": result["ports"],
                "processes": result["processes"],
            },
            recommendations=result["recommendations"],
        )
    except ImportError as e:
        logger.error(f"Failed to import Apollo checker: {e}")
        return ADCheckResponse(
            ad_system="apollo",
            overall_status="disconnected",
            details={"error": str(e)},
            recommendations=["请确保 carla_runner 模块已正确安装"],
        )
    except Exception as e:
        logger.error(f"Apollo check failed: {e}")
        return ADCheckResponse(
            ad_system="apollo",
            overall_status="disconnected",
            details={"error": str(e)},
            recommendations=[f"检查失败: {e}"],
        )


def _check_autoware(request: ADCheckRequest) -> ADCheckResponse:
    """Check Autoware connection status."""
    import os
    import subprocess
    
    details = {
        "ros_domain_id": request.ros_domain_id,
        "ros2_available": False,
        "nodes": [],
        "topics": [],
    }
    recommendations = []
    
    # 设置 ROS_DOMAIN_ID
    os.environ["ROS_DOMAIN_ID"] = str(request.ros_domain_id)
    
    # 检查 ros2 命令是否可用
    try:
        result = subprocess.run(
            ["ros2", "--version"],
            capture_output=True,
            timeout=5,
        )
        if result.returncode == 0:
            details["ros2_available"] = True
            details["ros2_version"] = result.stdout.decode().strip()
        else:
            recommendations.append("ros2 命令不可用，请检查 ROS 2 安装")
    except FileNotFoundError:
        recommendations.append("ros2 命令未找到，请安装 ROS 2 并 source setup.bash")
    except Exception as e:
        recommendations.append(f"检查 ros2 时出错: {e}")
    
    # 如果 ros2 可用，检查节点
    if details["ros2_available"]:
        try:
            # 获取节点列表
            result = subprocess.run(
                ["ros2", "node", "list"],
                capture_output=True,
                timeout=5,
            )
            if result.returncode == 0:
                nodes = result.stdout.decode().strip().split("\n")
                details["nodes"] = [n for n in nodes if n]
        except Exception:
            pass
        
        try:
            # 获取话题列表（只列出 Autoware 相关）
            result = subprocess.run(
                ["ros2", "topic", "list"],
                capture_output=True,
                timeout=5,
            )
            if result.returncode == 0:
                topics = result.stdout.decode().strip().split("\n")
                autoware_topics = [t for t in topics if "autoware" in t.lower() or "planning" in t.lower() or "control" in t.lower()]
                details["topics"] = autoware_topics[:20]  # 限制数量
        except Exception:
            pass
    
    # 判断状态
    if details["ros2_available"] and details["nodes"]:
        # 检查是否有 Autoware 节点
        autoware_nodes = [n for n in details["nodes"] if "autoware" in n.lower()]
        if autoware_nodes:
            overall_status = "connected"
        else:
            overall_status = "partial"
            recommendations.append("ROS 2 运行中，但未检测到 Autoware 节点")
    elif details["ros2_available"]:
        overall_status = "partial"
        recommendations.append("ROS 2 可用，但没有活跃节点")
    else:
        overall_status = "disconnected"
    
    return ADCheckResponse(
        ad_system="autoware",
        overall_status=overall_status,
        details=details,
        recommendations=recommendations,
    )


@router.get("/apollo/quick")
def quick_check_apollo(
    host: str = "localhost",
    port: int = 8888,
):
    """
    快速检查 Apollo Dreamview 是否可达。
    
    这是一个轻量级检查，只验证 Dreamview 端口是否响应。
    """
    try:
        from carla_runner.ad_bridge.apollo_bridge import ApolloConnectionChecker
        
        checker = ApolloConnectionChecker()
        
        # 只检查端口和 Dreamview
        port_open = checker.check_port(host, port, timeout=2.0)
        
        if not port_open:
            return {
                "status": "disconnected",
                "message": f"Dreamview 端口 {port} 未响应",
                "dreamview_url": f"http://{host}:{port}",
            }
        
        dreamview = checker.check_dreamview(host, port, timeout=3.0)
        
        return {
            "status": "connected" if dreamview["connected"] else "error",
            "message": "Dreamview 可访问" if dreamview["connected"] else dreamview.get("error", "未知错误"),
            "dreamview_url": f"http://{host}:{port}",
            "modules": dreamview.get("modules", {}),
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
        }
