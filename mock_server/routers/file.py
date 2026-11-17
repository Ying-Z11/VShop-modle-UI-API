"""文件管理路由：上传和下载

本模块对接测试框架的文件用例，所有接口都需携带有效 Token：
- POST /api/file/upload             上传文件（multipart/form-data，字段名 file）
- GET  /api/file/download/{filename} 下载已上传的文件
上传的文件统一存放在 mock_server/uploads/ 目录（模块导入时自动创建）。
"""
import os
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from fastapi.responses import FileResponse
from mock_server.routers.auth import get_current_user

router = APIRouter(prefix="/api/file", tags=["文件"])
# 上传目录：mock_server/uploads/（__file__ 在 routers/ 下，故向上跳两级再拼 uploads）
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)   # 导入本模块即建目录，exist_ok 保证重复启动不报错


@router.post("/upload")
async def upload_file(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """上传文件
    POST /api/file/upload（multipart/form-data，文件字段名 file）
    → 200 {"code":0, "message":"上传成功", "data":{"filename":..., "size":..., "path":...}}
    Token 无效 → 401

    UploadFile 由 FastAPI 自动解析 multipart 表单；这里用 await file.read()
    把整个文件读进内存再一次性写盘——mock 环境测试文件都很小，无需分块流式写入。
    注意：直接用 file.filename 拼路径，mock 环境不做路径穿越/重名防护。
    """
    # 以原始文件名落到 uploads 目录，同名文件会被覆盖
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    content = await file.read()              # 读取完整文件内容（bytes）
    with open(file_path, "wb") as f:         # "wb" 二进制写，保留原始字节，任何类型文件都不失真
        f.write(content)
    file_size = os.path.getsize(file_path)   # 落盘后取真实大小，作为响应回传给测试断言
    return {
        "code": 0,
        "message": "上传成功",
        "data": {
            "filename": file.filename,
            "size": file_size,
            "path": file_path,
        },
    }


@router.get("/download/{filename}")
def download_file(filename: str, user: dict = Depends(get_current_user)):
    """下载文件
    GET /api/file/download/{filename} → 200，响应体为文件内容，
    带 Content-Disposition: attachment; filename=...（由 FileResponse 自动设置）
    文件不存在 → 404；Token 无效 → 401
    """
    file_path = os.path.join(UPLOAD_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    # filename= 让浏览器下载时使用原名；测试框架可直接比对响应字节与上传内容是否一致
    return FileResponse(file_path, filename=filename)
