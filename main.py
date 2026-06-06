"""特种设备证书检查器主入口模块。

本模块是项目的启动入口，负责初始化日志系统、加载配置文件，
启动 HTTP 服务接收查询请求，并通过 Selenium 自动化浏览器完成证书查询。
"""

import json
import logging
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from selenium import webdriver

from src.browser.driver import create_driver
from src.browser.query import perform_query
from src.captcha.slider import handle_captcha, CaptchaTimeoutError
from src.database.mysql_client import MySQLClient
from src.scheduler.batch_query import BatchQueryScheduler
from src.server.api import start_server, SERVER_PORT

logger = logging.getLogger(__name__)

# ===== 模块级全局变量 =====
# 全局浏览器实例：用于程序退出时清理资源
browser_driver: webdriver.Chrome = None
# MySQL 客户端实例：用于程序退出时关闭连接
mysql_client: MySQLClient = None
# 定时批量查询调度器：用于程序退出时停止
batch_scheduler: BatchQueryScheduler = None


def setup_logging() -> logging.Logger:
    """配置并返回日志记录器。

    创建按日期命名的日志文件，并配置日志格式和级别。

    Returns:
        配置好的 logging.Logger 实例。
    """
    log_dir = "logs"
    log_level = "INFO"
    log_format = "%(asctime)s - %(levelname)s - %(name)s - %(message)s"

    current_year = datetime.now().strftime("%Y")
    year_log_dir = Path(log_dir) / current_year
    year_log_dir.mkdir(parents=True, exist_ok=True)

    log_filename = datetime.now().strftime("%Y%m%d") + ".log"
    log_file_path = year_log_dir / log_filename

    formatter = logging.Formatter(log_format)

    root_logger = logging.getLogger()
    
    # 清除已有的handlers，避免重复添加导致日志重复输出
    if root_logger.handlers:
        root_logger.handlers.clear()
    
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stderr)  # 使用 stderr 代替 stdout，PowerShell 对 stderr 无缓冲
    console_handler.setFormatter(formatter)
    console_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    root_logger.addHandler(console_handler)

    return root_logger


def load_config(config_path: str = "files/config.json") -> Dict[str, Any]:
    """加载配置文件。

    Args:
        config_path: 配置文件的路径。

    Returns:
        包含配置信息的字典。
    """
    config_file = Path(config_path)
    if not config_file.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(config_file, "r", encoding="utf-8") as f:
        config = json.load(f)

    return config


def set_console_title(title: str) -> None:
    """设置命令行窗口标题。

    Args:
        title: 窗口标题文本。
    """
    if os.name == "nt":
        os.system(f"title {title}")
    else:
        sys.stdout.write(f"\x1b]2;{title}\x07")
        sys.stdout.flush()


def init_browser() -> webdriver.Chrome:
    """初始化浏览器驱动。

    Returns:
        webdriver.Chrome: 浏览器驱动实例。
    """
    global browser_driver
    browser_driver = create_driver()
    return browser_driver


def handle_cert_query(cert_number: str, config: Dict[str, Any] = None) -> Dict[str, Any]:
    """处理证书查询请求。

    Args:
        cert_number: 从业资格证号。
        config: 配置字典，包含query.url、query.page_load_timeout、query.captcha_max_retries。

    Returns:
        查询结果字典。
    """
    global browser_driver
    driver = None

    # 从配置中读取查询参数
    query_config = (config or {}).get("query", {})
    query_url = query_config.get("url")
    page_load_timeout = query_config.get("page_load_timeout", 30)
    captcha_max_retries = query_config.get("captcha_max_retries", 20)
    # max_retries 可通过配置覆盖（定时批量查询模式下使用更大的值）
    max_retries = query_config.get("max_retries", 10)

    logger.info("=" * 50)
    logger.info(f"收到查询请求，证号: {cert_number}")
    logger.info("=" * 50)

    try:
        driver = create_driver()

        # 验证码识别有一定失败率，
        # 每次失败会关闭浏览器重新打开（获取新验证码图片）
        # max_retries 默认 10，可通过配置覆盖（定时批量查询模式下为 20）
        captcha_success = False

        for attempt in range(max_retries):
            logger.info(f"--- 第 {attempt + 1}/{max_retries} 次尝试 ---")

            try:
                logger.info("步骤1: 打开查询页面并填写证号")
                perform_query(driver, cert_number, query_url=query_url, page_load_timeout=page_load_timeout)

                logger.info("步骤2: 处理验证码")
                captcha_success = handle_captcha(driver, captcha_max_retries=captcha_max_retries)

                if captcha_success:
                    logger.info("步骤3: 验证码通过，等待结果页面加载")

                    # 使用显式等待而非固定sleep：
                    # WebDriverWait最多等10秒，元素一出现就返回，比固定sleep更快更稳定
                    try:
                        from selenium.webdriver.common.by import By
                        from selenium.webdriver.support import expected_conditions as EC
                        from selenium.webdriver.support.ui import WebDriverWait
                        from selenium.common.exceptions import NoSuchElementException, TimeoutException
                        target_xpath = '//*[@id="contentDetail"]/table[1]/tbody/tr[4]/td[8]'
                        wait = WebDriverWait(driver, 10)
                        element = wait.until(EC.presence_of_element_located((By.XPATH, target_xpath)))
                        date_value = element.text
                        logger.info(f"步骤4: 查询成功，到期日期: {date_value}")
                        logger.info("=" * 50)

                        return {
                            "success": True,
                            "cert_number": cert_number,
                            "message": "查询成功",
                            "data": {
                                "expiry_date": date_value
                            }
                        }
                    # 结果页元素未找到：说明证件不存在（查询结果为空）
                    except (NoSuchElementException, TimeoutException):
                        logger.warning(f"步骤4: 证件不存在 - {cert_number}")
                        logger.info("=" * 50)
                        return {
                            "success": False,
                            "cert_number": cert_number,
                            "message": "证件不存在",
                            "data": None
                        }
                    except Exception as e:
                        logger.error(f"步骤4: 获取数据失败: {e}", exc_info=True)
                        logger.info("=" * 50)
                        return {
                            "success": False,
                            "cert_number": cert_number,
                            "message": f"获取数据失败: {str(e)}",
                            "data": None
                        }
                else:
                    # 验证码验证失败，重新创建浏览器实例获取新验证码
                    logger.warning(f"第 {attempt + 1} 次验证码验证失败")
                    if attempt < max_retries - 1:
                        logger.info("准备重试...")
                        time.sleep(2)  # 等待2秒再重试，避免过快被网站识别为自动化
                        driver.quit()
                        driver = create_driver()
                    continue

            except TimeoutError as e:
                # 页面加载超时，直接返回错误，不重试
                logger.error(f"页面加载超时: {e}")
                logger.info("=" * 50)
                return {
                    "success": False,
                    "cert_number": cert_number,
                    "message": "无法打开公示信息查询平台",
                    "data": None
                }
            except CaptchaTimeoutError as e:
                # 验证码超时，直接返回错误，不重试
                logger.error(f"验证码超时: {e}")
                logger.info("=" * 50)
                return {
                    "success": False,
                    "cert_number": cert_number,
                    "message": "无法获取公示信息查询平台的验证码",
                    "data": None
                }
            except Exception as e:
                logger.error(f"第 {attempt + 1} 次尝试出错: {e}", exc_info=True)
                if attempt < max_retries - 1:
                    logger.info("准备重试...")
                    time.sleep(2)
                    try:
                        driver.quit()
                    except Exception:
                        pass
                    driver = create_driver()
                continue

        logger.warning(f"查询失败，已重试 {max_retries} 次")
        logger.info("=" * 50)
        return {
            "success": False,
            "cert_number": cert_number,
            "message": f"查询失败，已重试 {max_retries} 次",
            "data": None
        }

    except Exception as e:
        logger.error(f"查询证号 {cert_number} 时出错: {e}", exc_info=True)
        return {
            "success": False,
            "cert_number": cert_number,
            "message": f"查询出错: {str(e)}",
            "data": None
        }
    finally:
        if driver:
            try:
                driver.quit()
                logger.info("浏览器已关闭")
            except Exception as e:
                logger.error(f"关闭浏览器时出错: {e}")


def cleanup(signum: int = None, frame: Any = None) -> None:
    """清理资源并退出程序。

    由SIGINT/SIGTERM信号触发，确保浏览器进程被正确关闭。
    使用os._exit(0)强制退出，避免多线程环境下死锁。
    """
    logger.info("正在关闭程序...")
    global browser_driver, mysql_client, batch_scheduler

    # 停止定时批量查询
    if batch_scheduler:
        batch_scheduler.stop()

    # 关闭 MySQL 连接
    if mysql_client:
        mysql_client.close()

    if browser_driver:
        try:
            browser_driver.quit()
            logger.info("浏览器已关闭")
        except Exception as e:
            logger.warning(f"关闭浏览器时出错: {e}")
    
    logger.info("程序已退出")
    os._exit(0)


def main() -> None:
    """主函数。

    程序入口点，初始化日志、配置、浏览器，启动 HTTP 服务。
    """
    # 注册信号处理器：Ctrl+C和kill命令时优雅关闭
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    try:
        config = load_config()

        setup_logging()

        app_config = config.get("app", {})
        app_name = app_config.get("name", "Unknown")
        app_version = app_config.get("version", "0.0.0")

        # 从配置文件读取服务端口和并发限制
        server_config = config.get("server", {})
        server_port = server_config.get("port", SERVER_PORT)
        max_concurrent = server_config.get("max_concurrent_requests", 5)

        set_console_title(app_name)

        logger.info("=" * 50)
        logger.info(f"应用启动: {app_name} v{app_version}")
        logger.info(f"启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"HTTP 服务端口: {server_port}")
        logger.info(f"最大并发请求: {max_concurrent}")
        logger.info(f"查询接口: POST http://localhost:{server_port}/query")
        logger.info(f"请求格式: {{\"cert_number\": \"身份证号\"}}")

        # 打印已加载的查询配置，方便确认配置文件是否生效
        query_config = config.get("query", {})
        logger.info(f"查询地址: {query_config.get('url', '默认')}")
        logger.info(f"页面加载超时: {query_config.get('page_load_timeout', 30)}秒")
        logger.info(f"验证码最大点击次数: {query_config.get('captcha_max_retries', 20)}次")
        logger.info("=" * 50)

        logger.info("正在启动 HTTP 服务...")
        # 将配置绑定到查询函数，使每次请求都能访问配置参数
        query_handler = lambda cert_number: handle_cert_query(cert_number, config)
        start_server(query_handler, server_port, max_concurrent)
        logger.info(f"HTTP 服务已启动，监听端口 {server_port}，最大并发 {max_concurrent}")

        # 初始化 MySQL 和定时批量查询
        sq_config = config.get("scheduled_query", {})
        if sq_config.get("enabled", False):
            logger.info("正在初始化定时批量查询...")
            try:
                mysql_config = config.get("mysql", {})
                global mysql_client, batch_scheduler
                mysql_client = MySQLClient(mysql_config)

                query_handler_for_batch = lambda cert_number, cfg: handle_cert_query(cert_number, cfg)
                batch_scheduler = BatchQueryScheduler(config, query_handler_for_batch, mysql_client)
                batch_scheduler.start()

                logger.info(f"定时批量查询已启用，间隔 {sq_config.get('interval_minutes', 30)} 分钟")
                logger.info(f"  页面加载超时: {sq_config.get('page_load_timeout', 60)}秒")
                logger.info(f"  验证码最大点击次数: {sq_config.get('captcha_max_retries', 40)}次")
                logger.info(f"  单条记录最大重试: {sq_config.get('max_retries_per_record', 20)}次")
                logger.info(f"  连续失败停止: {sq_config.get('consecutive_fail_limit', 5)}条")
            except Exception as e:
                logger.error(f"MySQL 连接失败，定时批量查询未启动: {e}")
                logger.error("HTTP 接口查询不受影响，仅定时批量查询不可用")
        else:
            logger.info("定时批量查询未启用")

        logger.info("等待查询请求...")

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass

    except FileNotFoundError as e:
        logging.error(f"配置文件错误: {e}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        logging.error(f"配置文件格式错误: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"程序运行异常: {e}", exc_info=True)
        sys.exit(1)
    finally:
        cleanup()


if __name__ == "__main__":
    main()
