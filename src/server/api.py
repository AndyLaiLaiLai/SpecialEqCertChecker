"""HTTP 服务模块。

提供 REST API 接口，接收从业资格证号并触发证书查询流程。
"""

import json
import logging
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from typing import Any, Callable, Dict
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)

# HTTP服务端口：9998（避免与常用端口冲突）
SERVER_PORT = 9998


class QueryHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理器。

    支持的接口：
    - POST /query: 证书查询（请求体: {"cert_number": "证号"}）
    - GET /health: 健康检查（返回 {"status": "ok"}）
    """

    query_func: Callable[[str], Dict[str, Any]] = None
    # 并发控制信号量：限制同时处理的最大请求数，防止启动过多Chrome实例导致内存溢出
    _request_semaphore: threading.BoundedSemaphore = None
    _max_concurrent: int = 5

    def do_POST(self) -> None:
        """处理 POST 请求。"""
        try:
            parsed_path = urlparse(self.path)
            logger.info(f"收到 POST 请求: {self.path}")

            if parsed_path.path == "/query":
                self._handle_query()
            else:
                self._send_response(404, {"error": "Not Found", "path": self.path})
        except Exception as e:
            logger.error(f"处理 POST 请求时出错: {e}", exc_info=True)
            self._send_response(500, {"error": str(e)})

    def do_GET(self) -> None:
        """处理 GET 请求。"""
        try:
            parsed_path = urlparse(self.path)
            logger.info(f"收到 GET 请求: {self.path}")

            if parsed_path.path == "/health":
                self._send_response(200, {"status": "ok"})
            else:
                self._send_response(404, {"error": "Not Found", "path": self.path})
        except Exception as e:
            logger.error(f"处理 GET 请求时出错: {e}", exc_info=True)
            self._send_response(500, {"error": str(e)})

    def _handle_query(self) -> None:
        """处理证书查询请求。"""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            logger.info(f"请求体长度: {content_length}")
            
            body = self.rfile.read(content_length)
            logger.info(f"请求体内容: {body.decode('utf-8')}")
            
            data = json.loads(body.decode("utf-8"))

            cert_number = data.get("cert_number", "").strip()

            if not cert_number:
                self._send_response(400, {"error": "cert_number 参数不能为空"})
                return

            if QueryHandler.query_func is None:
                self._send_response(500, {"error": "查询功能未初始化"})
                return

            # 并发控制：尝试获取信号量，超时则返回 429
            semaphore = QueryHandler._request_semaphore
            if semaphore and not semaphore.acquire(timeout=3):
                logger.warning(f"并发请求超限（最大 {QueryHandler._max_concurrent}），拒绝请求")
                # RFC 6585: 429 响应应包含 Retry-After 头
                self.send_response(429)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Retry-After", "30")
                self.end_headers()
                response_body = json.dumps({
                    "error": "服务繁忙，当前处理请求数已达上限，请稍后重试",
                    "max_concurrent": QueryHandler._max_concurrent
                }, ensure_ascii=False).encode("utf-8")
                self.wfile.write(response_body)
                return

            try:
                result = QueryHandler.query_func(cert_number)
                self._send_response(200, result)
            finally:
                if semaphore:
                    semaphore.release()

        except json.JSONDecodeError:
            self._send_response(400, {"error": "请求体格式错误"})
        except Exception as e:
            logger.error(f"处理查询请求时出错: {e}", exc_info=True)
            self._send_response(500, {"error": str(e)})

    def _send_response(self, status_code: int, data: Dict[str, Any]) -> None:
        """发送 JSON 响应。

        Args:
            status_code: HTTP 状态码。
            data: 响应数据字典。
        """
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            response_body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.wfile.write(response_body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError) as e:
            logger.warning(f"客户端连接已断开: {e}")
        except Exception as e:
            logger.error(f"发送响应时出错: {e}")

    def log_message(self, format: str, *args: Any) -> None:
        """重写日志输出，使用项目的日志系统。"""
        logger.info(f"HTTP: {format % args}")


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    """支持多线程的HTTP服务器。

    使用ThreadingMixIn使每个请求在独立线程中处理，
    避免单个慢请求阻塞其他请求。
    """
    daemon_threads = True  # 守护线程：主程序退出时自动关闭


def create_server(query_func: Callable[[str], Dict[str, Any]], port: int = SERVER_PORT,
                   max_concurrent: int = 5) -> ThreadingHTTPServer:
    """创建 HTTP 服务器。

    Args:
        query_func: 证书查询函数，接收证号字符串，返回结果字典。
        port: 服务器端口，默认 9998。
        max_concurrent: 最大并发请求数，默认 5。

    Returns:
        ThreadingHTTPServer: 配置好的 HTTP 服务器实例。
    """
    QueryHandler.query_func = query_func
    QueryHandler._max_concurrent = max_concurrent
    QueryHandler._request_semaphore = threading.BoundedSemaphore(max_concurrent)
    server = ThreadingHTTPServer(("", port), QueryHandler)
    logger.info(f"HTTP 服务器已创建，监听端口: {port}，最大并发: {max_concurrent}")
    return server


def start_server(query_func: Callable[[str], Dict[str, Any]], port: int = SERVER_PORT,
                 max_concurrent: int = 5) -> threading.Thread:
    """在后台线程中启动 HTTP 服务器。

    Args:
        query_func: 证书查询函数。
        port: 服务器端口。
        max_concurrent: 最大并发请求数。

    Returns:
        threading.Thread: 服务器线程。
    """
    server = create_server(query_func, port, max_concurrent)

    def run_server() -> None:
        logger.info("HTTP 服务器启动中...")
        server.serve_forever()

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    logger.info("HTTP 服务器已在后台启动")
    return thread
