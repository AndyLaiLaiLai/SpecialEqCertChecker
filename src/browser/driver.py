"""浏览器 WebDriver 初始化模块。

负责配置和初始化 Selenium WebDriver，支持 Windows 和 Linux 平台。
在 Linux 无桌面环境下自动启用 headless 模式。
"""

import logging
import os
import platform
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

logger = logging.getLogger(__name__)

# ===== 浏览器路径配置 =====
# Windows和Linux分别配置Chrome和ChromeDriver路径
# Chrome和ChromeDriver版本必须匹配（当前使用v148）
WINDOWS_CHROME_EXE = "files/chrome/chrome.exe"
WINDOWS_CHROMEDRIVER = "files/chromedriver/chromedriver.exe"

LINUX_CHROME_EXE = "files/chrome-linux/google-chrome"
LINUX_CHROMEDRIVER = "files/chromedriver-linux/chromedriver"


def _is_linux_headless() -> bool:
    """检测是否需要在 Linux 下使用 headless 模式。

    Returns:
        bool: True 表示需要 headless 模式（无桌面环境）。
    """
    if platform.system() != "Linux":
        return False

    display = os.environ.get("DISPLAY")
    return not display


def _get_chrome_paths() -> tuple[str, str]:
    """根据操作系统获取 Chrome 和 ChromeDriver 路径。

    Returns:
        tuple: (chrome_path, chromedriver_path)
    """
    if platform.system() == "Windows":
        return WINDOWS_CHROME_EXE, WINDOWS_CHROMEDRIVER
    else:
        return LINUX_CHROME_EXE, LINUX_CHROMEDRIVER


def create_driver() -> webdriver.Chrome:
    """创建并返回配置好的 Chrome WebDriver 实例。

    根据操作系统自动选择 Chrome 路径，Linux 无桌面环境下启用 headless 模式。

    Returns:
        webdriver.Chrome: 配置好的 Chrome WebDriver 实例。

    Raises:
        FileNotFoundError: 当 Chrome 或 ChromeDriver 文件不存在时抛出。
    """
    chrome_path, chromedriver_path = _get_chrome_paths()
    chrome_path = Path(chrome_path).resolve()
    chromedriver_path = Path(chromedriver_path).resolve()

    use_headless = _is_linux_headless()

    if platform.system() == "Windows":
        if not chrome_path.exists():
            raise FileNotFoundError(f"Chrome 可执行文件不存在: {chrome_path}")
        if not chromedriver_path.exists():
            raise FileNotFoundError(f"ChromeDriver 可执行文件不存在: {chromedriver_path}")

    logger.debug(f"使用 Chrome: {chrome_path}")
    logger.debug(f"使用 ChromeDriver: {chromedriver_path}")
    if use_headless:
        logger.info("启用 headless 模式（无桌面环境）")

    options = Options()
    options.binary_location = str(chrome_path)
    # page_load_strategy="none"：不等待页面完全加载，加快启动速度
    # 查询页面元素通过显式等待(WebDriverWait)确保可用
    options.page_load_strategy = "none"

    if use_headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")

    # ===== Chrome启动参数 =====
    options.add_argument("--no-sandbox")                          # 禁用沙箱（Linux容器环境必须）
    options.add_argument("--disable-dev-shm-usage")                # 禁用/dev/shm（Linux小内存环境防止崩溃）
    options.add_argument("--disable-blink-features=AutomationControlled")  # 禁用自动化检测标志
    if not use_headless:
        options.add_argument("--start-maximized")                  # 窗口最大化（headless已设置固定尺寸）
    options.add_argument("--disable-extensions")                   # 禁用扩展（减少干扰）
    options.add_argument("--disable-infobars")                     # 禁用信息栏（"浏览器正受自动化测试软件控制"提示）

    # ===== 反自动化检测配置 =====
    # 移除"enable-automation"开关：防止Chrome显示自动化控制提示
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    # 禁用自动化扩展：防止某些网站检测到Selenium
    options.add_experimental_option("useAutomationExtension", False)
    # 禁用通知弹窗：防止页面通知干扰验证码操作
    options.add_experimental_option("prefs", {
        "profile.default_content_setting_values.notifications": 2
    })

    service = Service(executable_path=str(chromedriver_path))

    driver = webdriver.Chrome(service=service, options=options)

    # CDP命令：重写navigator.webdriver属性，使其返回undefined而非true
    # 原因：某些验证码服务通过navigator.webdriver检测自动化浏览器，
    # 重写后该属性对JavaScript不可见，绕过自动化检测
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                })
            """
        }
    )

    logger.info("Chrome WebDriver 初始化成功")
    return driver
