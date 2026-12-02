from fastapi import HTTPException, UploadFile


async def read_upload_limited(upload: UploadFile, limit: int, detail: str) -> bytes:
  """Bound application memory even when the declared upload size is missing or false.

  Multipart parsing happens earlier; configure a request-body limit at the reverse proxy too.
  """
  if upload.size is not None and upload.size > limit:
    raise HTTPException(status_code=413, detail=detail)
  content = bytearray()
  while True:
    chunk = await upload.read(min(1024 * 1024, limit + 1 - len(content)))
    if not chunk:
      return bytes(content)
    content.extend(chunk)
    if len(content) > limit:
      raise HTTPException(status_code=413, detail=detail)
