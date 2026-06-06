"""证书查询页面操作模块。

负责打开特种设备证书查询页面，填写从业资格证号，
并触发查询操作。
"""

import logging
import time

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

logger = logging.getLogger(__name__)

# ===== 查询页面配置（默认值，可通过配置文件覆盖）=====
DEFAULT_QUERY_URL = "https://cnse.e-cqs.cn/info-pub/pub"  # 特种设备证书查询页面URL
DEFAULT_PAGE_LOAD_TIMEOUT = 30  # 页面加载最大等待时间（秒）
MAX_INPUT_LENGTH = 24   # 证号最大长度（页24个输入框，每个框一位字符）
QUERY_BUTTON_ID = "Button1"  # 查询按钮的DOM ID


def open_query_page(driver: webdriver.Chrome, query_url: str = None, page_load_timeout: int = None) -> None:
    """打开特种设备证书查询页面。

    Args:
        driver: Selenium WebDriver 实例。
        query_url: 查询页面URL，默认使用配置文件中的地址。
        page_load_timeout: 页面加载最大等待时间（秒），默认30秒。

    Raises:
        TimeoutError: 当页面在指定时间内未加载完成时抛出。
    """
    url = query_url or DEFAULT_QUERY_URL
    timeout = page_load_timeout or DEFAULT_PAGE_LOAD_TIMEOUT

    logger.info(f"正在打开查询页面: {url}")
    driver.get(url)

    # 等待页面加载完成：以输入框容器出现为准
    # 选择器.search-num-box-ul：证号输入框的外层ul容器
    try:
        wait = WebDriverWait(driver, timeout)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".search-num-box-ul")))
        logger.info("查询页面加载完成")
    except Exception:
        raise TimeoutError(f"无法打开公示信息查询平台")


def fill_certificate_number(driver: webdriver.Chrome, cert_number: str) -> None:
    """将从业资格证号填写到 24 个输入框中。

    使用 JavaScript 批量设置，避免逐个输入的高延迟。

    Args:
        driver: Selenium WebDriver 实例。
        cert_number: 从业资格证号字符串。

    Raises:
        ValueError: 当证号长度超过 24 位时抛出。
    """
    if len(cert_number) > MAX_INPUT_LENGTH:
        raise ValueError(f"证号长度不能超过 {MAX_INPUT_LENGTH} 位，当前长度: {len(cert_number)}")

    logger.info(f"正在填写证号: {cert_number} (长度: {len(cert_number)})")

    # 用 JavaScript 一次性设置所有输入框的值并触发 input 事件
    # 为什么用JS而非Selenium逐个输入：
    # 1. 24个输入框×3次操作(findElement+sendKeys+事件) = 72次WebDriver往返，耗时约10秒
    # 2. JS批量执行只需一次WebDriver调用，耗时<100ms
    # 3. dispatchEvent触发input/change事件，确保前端框架感知到值变化
    js_code = """
    var chars = arguments[0];
    for (var i = 0; i < chars.length; i++) {
        var input = document.querySelector('input[input-no="' + (i + 1) + '"]');
        if (input) {
            input.value = chars[i];
            input.dispatchEvent(new Event('input', {bubbles: true}));
            input.dispatchEvent(new Event('change', {bubbles: true}));
        }
    }
    """
    driver.execute_script(js_code, cert_number)
    logger.info("证号填写完成")


def click_query_button(driver: webdriver.Chrome) -> None:
    """点击查询按钮。

    点击后会触发验证码弹窗。

    Args:
        driver: Selenium WebDriver 实例。
    """
    logger.info("正在点击查询按钮")
    query_button = driver.find_element(By.ID, QUERY_BUTTON_ID)
    driver.execute_script("arguments[0].click();", query_button)
    logger.info("已点击查询按钮，等待验证码弹窗")


def perform_query(driver: webdriver.Chrome, cert_number: str, query_url: str = None, page_load_timeout: int = None) -> None:
    """执行完整的查询流程：打开页面、填写证号、点击查询。

    Args:
        driver: Selenium WebDriver 实例。
        cert_number: 从业资格证号。
        query_url: 查询页面URL。
        page_load_timeout: 页面加载最大等待时间（秒）。
    """
    open_query_page(driver, query_url, page_load_timeout)
    time.sleep(0.3)  # 短暂等待确保页面元素可交互（DOM已加载但可能未完成事件绑定）
    fill_certificate_number(driver, cert_number)
    time.sleep(0.1)  # 短暂等待确保JS设置的值已生效
    click_query_button(driver)
