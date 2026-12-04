"""联网工具的公共零件：HTTP 取页、编码判定、HTML 转纯文本、内网拦截。

原则和 _fs_guard.py 一样：能不能出界由代码判断，跟模型说了什么无关。
搜索/抓网页会带回来外来文本，那些文本只是资料，不是指令——护栏必须写在代码里。
"""
import datetime
import html as html_lib
import ipaddress
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

DEFAULT_TIMEOUT = 20
DEFAULT_MAX_BYTES = 524288


def cfg_get(ctx, key, default=""):
    cfg = (ctx or {}).get("cfg") or {}
    value = cfg.get(key, "")
    return value if value != "" else default


def cfg_int(ctx, key, default):
    try:
        return int(str(cfg_get(ctx, key, str(default))).strip())
    except Exception:
        return default


def cfg_bool(ctx, key, default=False):
    return str(cfg_get(ctx, key, "true" if default else "false")).lower() in (
        "1", "true", "yes", "on")


# ---------------------------------------------------------------- 出界判定

def _bad_host(host):
    """字面判断：localhost / 回环 / 私网 / .local 之类一律算内网。"""
    host = (host or "").strip().lower()
    if not host:
        return True
    if host in ("localhost", "0.0.0.0") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return False


def _resolves_private(host):
    """域名解析后再看一遍：把 "内网域名" 和简单的 DNS 重绑定一起挡掉。"""
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except Exception:
        return False
    for item in infos:
        addr = item[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return True
    return False


def check_url(url, ctx, allow_private=None):
    """只放行 http/https 的公网地址；内网、回环、file: 一律 PermissionError。"""
    if allow_private is None:
        allow_private = cfg_bool(ctx, "WEB_FETCH_ALLOW_PRIVATE", False)
    parsed = urllib.parse.urlsplit((url or "").strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("only http/https url allowed, got %r" % (parsed.scheme or url))
    host = parsed.hostname
    if not host:
        raise ValueError("url has no host: %s" % url)
    if allow_private:
        return parsed
    if _bad_host(host) or _resolves_private(host):
        raise PermissionError("private/loopback host refused: %s "
                              "(set WEB_FETCH_ALLOW_PRIVATE=true to allow)" % host)
    return parsed


# ---------------------------------------------------------------- HTTP

class _RedirectGuard(urllib.request.HTTPRedirectHandler):
    """跳转也过一遍 check_url：公网页面 302 到 127.0.0.1 这种绕法必须挡在第二跳。"""

    def __init__(self, ctx):
        self.ctx = ctx

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.ctx)
        return urllib.request.HTTPRedirectHandler.redirect_request(
            self, req, fp, code, msg, headers, newurl)


def http_get(url, ctx=None, data=None, headers=None, timeout=None, max_bytes=None):
    """GET/POST 一个地址，返回 (content_type, raw_bytes, final_url)。

    超时重试一次：国内直连境外站点偶发读超时，重试比让模型重写整轮便宜。
    只重试超时，不重试 HTTPError——403/429 再打一次还是同一个结果。
    TLS 证书校验默认开着；自签/代理环境可显式 WEB_TLS_INSECURE=true 放行。
    """
    timeout = timeout or cfg_int(ctx, "WEB_FETCH_TIMEOUT", DEFAULT_TIMEOUT)
    max_bytes = max_bytes or cfg_int(ctx, "WEB_FETCH_MAX_BYTES", DEFAULT_MAX_BYTES)
    hdrs = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
            "Accept-Encoding": "identity"}
    hdrs.update(headers or {})

    def _once(insecure=False):
        handlers = [_RedirectGuard(ctx)]
        if insecure:
            handlers.append(urllib.request.HTTPSHandler(
                context=ssl._create_unverified_context()))
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, data=data, headers=hdrs)
        with opener.open(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read(max_bytes + 1)
            return ctype, raw, (resp.geturl() or url)

    for attempt in (0, 1):
        try:
            return _once()
        except urllib.error.HTTPError:
            raise
        except (TimeoutError, socket.timeout) as e:
            if attempt:
                raise
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, ssl.SSLCertVerificationError) or \
                    "CERTIFICATE_VERIFY_FAILED" in str(reason):
                if cfg_bool(ctx, "WEB_TLS_INSECURE", False):
                    return _once(insecure=True)
                raise
            if not isinstance(reason, (TimeoutError, socket.timeout)) or attempt:
                raise
        time.sleep(1)
    raise RuntimeError("unreachable: %s" % url)


# ---------------------------------------------------------------- 解码

_CS_RE = re.compile(rb'charset=["\']?\s*([\w\-]+)', re.I)


def decode_body(raw, content_type=""):
    """先看响应头，再看 HTML 里的 meta，最后按 UTF-8 兜底。"""
    charset = ""
    m = _CS_RE.search((content_type or "").encode("latin-1", "ignore"))
    if m:
        charset = m.group(1).decode("latin-1")
    if not charset:
        m = _CS_RE.search(raw[:4096])
        if m:
            charset = m.group(1).decode("latin-1")
    for cs in (charset, "utf-8", "gb18030"):
        if not cs:
            continue
        try:
            return raw.decode(cs, "replace")
        except LookupError:
            continue
    return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------- HTML 转文本

class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "canvas", "select"}
    BLOCK = {"p", "div", "br", "li", "tr", "hr", "h1", "h2", "h3", "h4", "h5",
             "h6", "section", "article", "ul", "ol", "table", "td", "th",
             "blockquote", "pre", "dd", "dt", "figcaption"}

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.out = []
        self.title = ""
        self._in_title = False
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self._skip += 1
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title += data
            return
        self.out.append(data)


def html_to_text(markup):
    """HTML → (title, 纯文本)。只保留可读正文，脚本/样式整段丢掉。"""
    parser = _TextExtractor()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:
        # 半截 HTML 也能出文本，解析崩了就退化成粗暴去标签
        pass
    text = "".join(parser.out)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t\u00a0\u3000]+", " ", ln).strip() for ln in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    title = re.sub(r"\s+", " ", parser.title or "").strip()
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", markup, re.S | re.I)
        title = clean_text(m.group(1)) if m else ""
    return title, text


def clean_text(s):
    """去标签 + 反转义 + 压空白，用于搜索摘要。"""
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html_lib.unescape(s)
    s = s.replace("\u200b", "").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()


def abs_url(base, href):
    href = html_lib.unescape((href or "").strip())
    if not href:
        return ""
    return urllib.parse.urljoin(base, href)


def env_key(ctx, name="SEARCH_API_KEY", fallback_env=""):
    """配置优先，其次 SEARCH_API_KEY_ENV 指定的变量，最后按 provider 的常见变量名找。

    都没有就返回空串，由调用方报错——不在代码里猜一个密钥。
    """
    value = cfg_get(ctx, name, "").strip()
    if value:
        return value
    names = []
    for candidate in (cfg_get(ctx, "SEARCH_API_KEY_ENV", "").strip(), fallback_env):
        if candidate and candidate not in names:
            names.append(candidate)
    for env_name in names:
        found = os.environ.get(env_name, "").strip()
        if found:
            return found
    return ""


# ---------------------------------------------------------------- 来源登记表
# 一轮对话里的网页来源统一编号（1、2、3…），工具输出里带上这些号，
# 模型回答时用 [n] 引用，主循环再拿它和这张表对账——引用才可校验。

def source_list(ctx):
    if ctx is None:
        return []
    reg = ctx.get("web_sources")
    if reg is None:
        reg = []
        ctx["web_sources"] = reg
    return reg


def register_source(ctx, url, title=""):
    """登记一条来源，返回它的编号（同 URL 复用旧号）；ctx 为空则返回 0。"""
    if ctx is None:
        return 0
    reg = source_list(ctx)
    for index, item in enumerate(reg, 1):
        if item["url"] == url:
            return index
    reg.append({"url": url, "title": title or ""})
    return len(reg)


def reset_sources(ctx):
    if ctx is not None:
        ctx["web_sources"] = []


# ---------------------------------------------------------------- 打分与重排
# 轻量重排：不训练模型，只把"相关 / 权威 / 新鲜"三件事各算一分再合起来。

AUTHORITY = {
    "docs.python.org": 0.95, "developer.mozilla.org": 0.9, "kernel.org": 0.9,
    "nginx.org": 0.9, "readthedocs.io": 0.85, "github.com": 0.85,
    "stackoverflow.com": 0.85, "arxiv.org": 0.9, "huggingface.co": 0.85,
    "arm.com": 0.85, "rock-chips.com": 0.85, "gov.cn": 0.9, "edu.cn": 0.8,
    "wikipedia.org": 0.75, "csdn.net": 0.5, "juejin.cn": 0.5,
    "zhihu.com": 0.5, "baike.baidu.com": 0.4, "medium.com": 0.45,
}
DEFAULT_AUTHORITY = 0.6

_EN_WORD = re.compile(r"[a-z0-9][a-z0-9_+.\-]{1,}")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")


def query_terms(query):
    """把查询拆成打分用的词：英文按词切，中文取双字组（够用且不引进分词器）。"""
    text = (query or "").lower()
    terms = _EN_WORD.findall(text)
    for run in _CJK_RUN.findall(text):
        if len(run) <= 2:
            terms.append(run)
        else:
            terms.extend(run[i:i + 2] for i in range(len(run) - 1))
    out = []
    for term in terms:
        if term not in out:
            out.append(term)
    return out[:24]


def relevance(title, snippet, terms):
    """标题命中比摘要命中值钱：0~1。"""
    if not terms:
        return 0.0
    title = (title or "").lower()
    snippet = (snippet or "").lower()
    score = 0.0
    for term in terms:
        if term in title:
            score += 1.0
        elif term in snippet:
            score += 0.5
    return min(1.0, score / max(1.0, len(terms) * 0.6))


def authority_of(url):
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    best = DEFAULT_AUTHORITY
    for domain, score in AUTHORITY.items():
        if host == domain or host.endswith("." + domain):
            best = max(best, score)
    return best


_DATE_ABS = re.compile(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})")
_DATE_REL = re.compile(r"(\d+)\s*(分钟|小时|天|周|个月|年)前")
_REL_DAYS = {"分钟": 0.0, "小时": 0.0, "天": 1.0, "周": 7.0, "个月": 30.0, "年": 365.0}


def freshness(text, now=None):
    """从摘要里的日期线索估算新鲜度，0~1；看不出来给中性 0.4。"""
    text = text or ""
    now = now or datetime.datetime.now()
    hit = _DATE_ABS.search(text)
    if hit:
        try:
            date = datetime.datetime(int(hit.group(1)), int(hit.group(2)), int(hit.group(3)))
            days = max(0.0, (now - date).days)
            return max(0.1, 1.0 - days / 365.0)
        except ValueError:
            return 0.4
    hit = _DATE_REL.search(text)
    if hit:
        days = float(hit.group(1)) * _REL_DAYS.get(hit.group(2), 1.0)
        return max(0.1, 1.0 - days / 365.0)
    return 0.4


def rank_items(items, terms):
    """给每条结果打 0~1 的总分并排序：相关 55%、权威 25%、新鲜 20%。"""
    for item in items:
        item["score"] = round(
            0.55 * relevance(item.get("title"), item.get("snippet"), terms)
            + 0.25 * authority_of(item.get("url"))
            + 0.20 * freshness((item.get("snippet") or "") + " " + (item.get("date") or "")),
            3)
    return sorted(items, key=lambda it: it["score"], reverse=True)


def dedupe(items):
    """同 URL 丢一个；标题去掉符号后相同的也丢掉（同稿多站转载）。"""
    seen_url, seen_title, out = set(), set(), []
    for item in items:
        url = item.get("url") or ""
        if not url or url in seen_url:
            continue
        norm = re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", (item.get("title") or "").lower())
        key = norm[:24]
        if key and key in seen_title:
            continue
        seen_url.add(url)
        if key:
            seen_title.add(key)
        out.append(item)
    return out

