from fastapi import APIRouter

from app.core.config import settings

router = APIRouter()


@router.get("/status")
def get_system_status() -> dict[str, dict[str, str]]:
  storage_mode = settings.storage_backend.lower().strip() or "local"
  model_status = "已配置" if settings.llm_api_key and settings.llm_base_url and settings.llm_model else "本地兜底"
  return {
    "files": {
      "label": "课件资料",
      "status": "已启用",
      "description": "课件解析成功后可用于课程检索",
      "tone": "green",
    },
    "assistant": {
      "label": "智能伴学",
      "status": model_status,
      "description": "模型配置已填写，尚未验证连接" if model_status == "已配置" else "当前使用本地资料摘要，未调用外部模型",
      "tone": "blue" if model_status == "已配置" else "gold",
    },
    "records": {
      "label": "学习记录",
      "status": "已启用",
      "description": "关键学习行为自动沉淀",
      "tone": "gold",
    },
    "storage": {
      "label": "文件存储",
      "status": storage_mode.upper(),
      "description": "当前配置的存储方式，未检测连通性",
      "tone": "green" if storage_mode == "minio" else "default",
    },
  }
