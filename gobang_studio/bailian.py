"""OpenAI-compatible Alibaba Cloud Model Studio client for selecting a board move."""
from dataclasses import dataclass, field
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .game import BLACK, SIZE, GameError


SHARED_GATEWAYS = {
    "cn-beijing": "dashscope.aliyuncs.com",
    "ap-southeast-1": "dashscope-intl.aliyuncs.com",
    "cn-hongkong": "cn-hongkong.dashscope.aliyuncs.com",
    "us-east-1": "dashscope-intl.aliyuncs.com",
    "eu-central-1": "dashscope-intl.aliyuncs.com",
    "ap-northeast-1": "dashscope-intl.aliyuncs.com",
}
TIMEOUT = 6
RESPONSE_LIMIT = 64 * 1024
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,119}")
WORKSPACE_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
POINT_PROMPT = (
    "You select one Gomoku intersection from the provided legal candidates. "
    "The board rows contain B for black, W for white and . for empty. "
    "Coordinates are zero-based [row, column]. Prefer moves that make forcing threats "
    "or defend the opponent's threats. Return only one JSON object, "
    'for example {"point":[7,8]}. Choose the exact coordinates of an allowed candidate.'
)


class BailianError(GameError):
    """A safe diagnostic about the provider, suitable for display in the app."""


@dataclass(frozen=True)
class Settings:
    key: str = field(repr=False)
    model: str
    region: str
    workspace: str = ""

    @classmethod
    def parse(cls, data):
        if data is None:
            raise BailianError("未填写百炼 API Key")
        if not isinstance(data, dict):
            raise BailianError("百炼设置格式无效")
        key, model = data.get("key"), data.get("model")
        region, workspace = data.get("region"), data.get("workspace", "")
        if not isinstance(key, str) or not re.fullmatch(r"[\x21-\x7e]{1,512}", key):
            raise BailianError("请填写有效的百炼 API Key")
        if not isinstance(model, str) or not MODEL_NAME.fullmatch(model):
            raise BailianError("请填写有效的百炼模型名称")
        if not isinstance(region, str) or region not in SHARED_GATEWAYS:
            raise BailianError("请选择 API Key 所属地域")
        if not isinstance(workspace, str) or (workspace and not WORKSPACE_ID.fullmatch(workspace)):
            raise BailianError("工作空间 ID 格式无效")
        return cls(key, model, region, workspace)

    @property
    def endpoint(self):
        host = SHARED_GATEWAYS[self.region]
        if self.workspace:
            host = f"{self.workspace}.{self.region}.maas.aliyuncs.com"
        return f"https://{host}/compatible-mode/v1/chat/completions"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A Bearer key may only be sent to the selected official gateway.
        return None


def completion(settings, prompt):
    payload = {
        "model": settings.model,
        "messages": [{"role": "system", "content": POINT_PROMPT},
                     {"role": "user", "content": prompt}],
        "max_tokens": 128,
    }
    if settings.model in ("qwen-flash", "qwen-plus"):
        payload["enable_thinking"] = False
    request = Request(
        settings.endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + settings.key, "Content-Type": "application/json",
                 "Accept": "application/json"},
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=TIMEOUT) as response:
            raw = response.read(RESPONSE_LIMIT + 1)
    except HTTPError as error:
        status = error.code
        error.close()
        if status in (401, 403):
            raise BailianError("百炼拒绝访问，请检查 API Key、地域和工作空间") from None
        if status == 429:
            raise BailianError("百炼暂时限流，请稍后重试") from None
        if status in (400, 404):
            raise BailianError("百炼未接受请求，请检查模型名称与地域权限") from None
        raise BailianError(f"百炼请求失败（HTTP {status}）") from None
    except (URLError, TimeoutError, OSError, HTTPException) as error:
        if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
            raise BailianError("百炼响应超时") from None
        raise BailianError("无法连接百炼，请检查网络") from None
    try:
        if len(raw) > RESPONSE_LIMIT:
            raise ValueError
        content = json.loads(raw)["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError
        return content
    except (KeyError, IndexError, TypeError, ValueError, RecursionError):
        raise BailianError("百炼返回了无法读取的内容") from None


def choose(settings, board, color, rule, allowed):
    position = {
        "board": ["".join(".BW"[cell] for cell in row) for row in board],
        "play": "black" if color == BLACK else "white",
        "rule": rule,
        "candidates": allowed,
    }
    content = completion(settings, json.dumps(position)).strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", content, re.IGNORECASE | re.DOTALL)
    try:
        value = json.loads(fenced[1] if fenced else content)["point"]
        if not isinstance(value, list) or len(value) != 2 or any(type(v) is not int for v in value):
            raise ValueError
        point = tuple(value)
    except (KeyError, TypeError, ValueError, RecursionError):
        raise BailianError("百炼没有返回有效的落子坐标") from None
    if point not in allowed:
        raise BailianError("百炼返回了候选之外的落点")
    return point


def check(data):
    settings = Settings.parse(data)
    board = [[0] * SIZE for _ in range(SIZE)]
    center = SIZE // 2
    choose(settings, board, BLACK, "freestyle", ((center, center),))
    return {"model": settings.model}
