"""定时批量查询模块。

每 30 分钟从 MySQL 读取 expire_date_ai='new' 的记录，
遍历调用查询接口，根据结果更新数据库。
"""

import logging
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from src.database.mysql_client import MySQLClient

logger = logging.getLogger(__name__)


class BatchQueryScheduler:
    """定时批量查询调度器。

    从 MySQL 读取待处理记录，逐条调用查询函数，根据结果更新数据库。
    支持连续失败停止、成功重复遍历等策略。

    Attributes:
        config: 完整配置字典。
        query_func: 查询函数引用，接收 (cert_number, config) 参数。
        mysql_client: MySQL 客户端实例。
        interval_minutes: 执行间隔（分钟）。
    """

    def __init__(self, config: Dict[str, Any], query_func: Callable,
                 mysql_client: MySQLClient) -> None:
        """初始化调度器。

        Args:
            config: 完整配置字典。
            query_func: 证书查询函数，签名为 (cert_number, config) -> Dict。
            mysql_client: MySQL 客户端实例。
        """
        self.config = config
        self.query_func = query_func
        self.mysql_client = mysql_client

        sq_config = config.get("scheduled_query", {})
        self.interval_minutes = sq_config.get("interval_minutes", 30)
        self.consecutive_fail_limit = sq_config.get("consecutive_fail_limit", 5)
        self.repeat_on_success = sq_config.get("repeat_on_success", True)
        self.run_on_startup = sq_config.get("run_on_startup", True)

        self._running = True
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """启动定时任务线程。"""
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info(f"定时批量查询已启动，间隔 {self.interval_minutes} 分钟")

    def stop(self) -> None:
        """停止定时任务。"""
        self._running = False
        logger.info("定时批量查询已停止")

    def _loop(self) -> None:
        """主循环：启动时立即执行一次，然后等待 -> 执行任务。"""
        first_run = self.run_on_startup
        while self._running:
            try:
                if first_run:
                    logger.info("定时批量查询：启动后立即执行第一轮...")
                    first_run = False
                else:
                    # 等待指定间隔
                    logger.info(f"定时批量查询：等待 {self.interval_minutes} 分钟后开始下一轮...")
                    if not self._wait(self.interval_minutes * 60):
                        break

                # 执行任务
                self._run_task()

            except Exception as e:
                logger.error(f"定时批量查询异常: {e}", exc_info=True)
                # 异常后仍然继续等待下一轮

    def _wait(self, seconds: int) -> bool:
        """可中断的等待。

        Args:
            seconds: 等待秒数。

        Returns:
            是否完成等待（False 表示被 stop() 中断）。
        """
        end_time = time.time() + seconds
        while time.time() < end_time:
            if not self._running:
                return False
            time.sleep(1)
        return True

    def _run_task(self) -> None:
        """执行一次批量查询任务。"""
        logger.info("=" * 60)
        logger.info("定时批量查询：开始执行任务")
        logger.info("=" * 60)

        try:
            # 从 MySQL 读取待处理记录
            records = self.mysql_client.fetch_new_records()
        except Exception as e:
            logger.error(f"MySQL 连接失败，本轮任务跳过: {e}")
            return

        if not records:
            logger.info("定时批量查询：无待处理记录")
            return

        # 第一轮遍历
        has_success = self._iterate_records(records)

        # 如果有成功记录且配置了重复遍历，再遍历一次
        if has_success and self.repeat_on_success:
            logger.info("定时批量查询：存在成功记录，进行第二轮遍历")
            # 重新读取记录（因为部分记录可能已被更新）
            records = self.mysql_client.fetch_new_records()
            if records:
                self._iterate_records(records)

        logger.info("定时批量查询：本轮任务完成")

    def _iterate_records(self, records: List[Dict[str, Any]]) -> bool:
        """遍历记录列表，逐条查询并更新。

        Args:
            records: 待处理记录列表。

        Returns:
            是否有成功的记录。
        """
        consecutive_fails = 0
        has_success = False
        total = len(records)

        for idx, record in enumerate(records, 1):
            if not self._running:
                break

            driver_id = record["driver_id"]
            cert_number = record["drive_license_no"]
            expire_date = record.get("expire_date", "")

            logger.info(f"--- [{idx}/{total}] 查询证号: {cert_number} (driver_id={driver_id}) ---")

            try:
                result = self._query_single(cert_number)
                success = self._process_result(result, driver_id, expire_date)

                if success:
                    has_success = True
                    consecutive_fails = 0
                else:
                    consecutive_fails += 1
                    logger.warning(
                        f"第 {idx} 条记录查询未获得明确结果，"
                        f"连续失败: {consecutive_fails}/{self.consecutive_fail_limit}"
                    )

            except Exception as e:
                consecutive_fails += 1
                logger.error(f"处理记录出错 (driver_id={driver_id}): {e}", exc_info=True)

            # 连续失败达到上限，停止本轮遍历
            if consecutive_fails >= self.consecutive_fail_limit:
                logger.warning(
                    f"连续 {consecutive_fails} 条记录未成功，停止本轮遍历"
                )
                break

        return has_success

    def _query_single(self, cert_number: str) -> Dict[str, Any]:
        """调用查询函数查询单条记录。

        使用 scheduled_query 配置的超时和重试参数。

        Args:
            cert_number: 证件号。

        Returns:
            查询结果字典。
        """
        # 构造覆盖配置：使用 scheduled_query 的超时/重试参数
        sq_config = self.config.get("scheduled_query", {})
        override_config = dict(self.config)
        override_config["query"] = {
            "url": self.config.get("query", {}).get("url"),
            "page_load_timeout": sq_config.get("page_load_timeout", 60),
            "captcha_max_retries": sq_config.get("captcha_max_retries", 40),
            "max_retries": sq_config.get("max_retries_per_record", 20),
        }
        return self.query_func(cert_number, override_config)

    @staticmethod
    def _normalize_date(date_str: str) -> str:
        """标准化日期格式为 yyyy-mm-dd 或 yyyy-mm。

        支持的输入格式：
        - 2029-08-31, 2029-8-31
        - 2029/08/31, 2029/8/31
        - 2029-08, 2029/08 (只有年月)
        - 2023年06月至2027年06月 (取后面的日期)

        Args:
            date_str: 原始日期字符串。

        Returns:
            标准化后的日期字符串，无法解析时返回原始字符串。
        """
        if not date_str:
            return ""
        # 兼容 datetime.date 对象
        if not isinstance(date_str, str):
            date_str = str(date_str)
        date_str = date_str.strip()
        # 匹配范围格式: "2023年06月至2027年06月"，取后面的日期
        range_match = re.search(r'至\s*(\d{4})年(\d{1,2})月', date_str)
        if range_match:
            y, m = range_match.groups()
            return f"{y}-{int(m):02d}"
        # 匹配 yyyy-mm-dd 或 yyyy/mm/dd (月日可以是单数字)
        match = re.match(r'^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$', date_str)
        if match:
            y, m, d = match.groups()
            return f"{y}-{int(m):02d}-{int(d):02d}"
        # 匹配只有年月: yyyy-mm 或 yyyy/mm
        match = re.match(r'^(\d{4})[-/](\d{1,2})$', date_str)
        if match:
            y, m = match.groups()
            return f"{y}-{int(m):02d}"
        return date_str

    def _process_result(self, result: Dict[str, Any], driver_id: Any,
                        expire_date: str) -> bool:
        """处理查询结果，决定是否更新数据库。

        Args:
            result: 查询结果字典。
            driver_id: 人员 ID。
            expire_date: 记录中原有的有效期。

        Returns:
            是否获得了明确结果并更新了数据库（True 表示成功处理）。
        """
        success = result.get("success", False)
        message = result.get("message", "")

        # 情况1：证件不存在
        if not success and message == "证件不存在":
            logger.info("证件不存在，更新 expire_date_ai='NOT_FOUND'")
            return self.mysql_client.update_expiry_date(driver_id, "NOT_FOUND")

        # 情况2：查询成功
        if success and result.get("data"):
            queried_date = result["data"].get("expiry_date", "")

            # 标准化日期格式后比较
            norm_queried = self._normalize_date(queried_date)
            norm_record = self._normalize_date(expire_date) if expire_date else ""

            is_date_match = False
            if norm_record and norm_queried:
                if len(norm_queried) <= 7 and norm_record[:7] == norm_queried[:7]:
                    # 查询结果只有年月，比较年月部分
                    is_date_match = True
                elif norm_queried == norm_record:
                    # 完整日期比较
                    is_date_match = True

            if is_date_match:
                logger.info(f"日期正确 ({queried_date})，更新 expire_date_ai='MATCH'")
                return self.mysql_client.update_expiry_date(driver_id, "MATCH")
            else:
                # 日期不同，更新为查询到的原始日期
                logger.info(
                    f"日期不同: 记录={expire_date}, 查询={queried_date}，"
                    f"更新 expire_date_ai='{queried_date}'"
                )
                return self.mysql_client.update_expiry_date(driver_id, queried_date)

        # 其他情况：不更新，返回 False
        logger.info(f"未获得明确结果 (message={message})，不更新数据库")
        return False
