"""In-memory sliding-window rate limiting (single instance). Phase 1:
bounded key table so IP-spraying cannot grow memory without limit.
Shared/Redis limiting remains required before multi-instance scaling."""
import time, threading
from collections import defaultdict, deque
from fastapi.responses import JSONResponse
from core.config import settings
class RateLimitMiddleware:
 def __init__(self, app): self.app=app; self.hits=defaultdict(deque); self.lock=threading.Lock()
 async def __call__(self, scope, receive, send):
  if scope["type"]!="http": return await self.app(scope,receive,send)
  path=scope.get("path","")
  limit=settings.auth_rate_limit_per_minute if path.startswith("/api/v1/auth/") else settings.rate_limit_per_minute
  if limit<=0: return await self.app(scope,receive,send)
  ip=(scope.get("client") or ("unknown",))[0]
  if settings.trust_proxy_headers:
   h=dict(scope.get("headers") or []); x=h.get(b"x-forwarded-for",b"").decode().split(",")[0].strip()
   if x: ip=x
  key=(ip,"auth" if path.startswith("/api/v1/auth/") else "api"); now=time.monotonic()
  with self.lock:
   if len(self.hits)>10000:  # prune stale buckets, cap memory
    for k in [k for k,v in self.hits.items() if not v or v[-1]<=now-60]: del self.hits[k]
   q=self.hits[key]
   while q and q[0]<=now-60: q.popleft()
   if len(q)>=limit:
    retry=max(1,int(60-(now-q[0]))+1)
    return await JSONResponse({"detail":"Rate limit exceeded"},status_code=429,headers={"Retry-After":str(retry)})(scope,receive,send)
   q.append(now)
  await self.app(scope,receive,send)
