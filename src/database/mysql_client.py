"""MySQL 数据库操作模块。

封装 MySQL 连接池和 CRUD 操作，支持开发模式下的 SQL 确认。
"""

import logging
from typing import Any, Dict, List, Optional

import pymysql

logger = logging.getLogger(__name__)


class MySQLClient:
    """MySQL 数据库客户端。

    提供查询和更新 mon_driver 表的操作，支持开发模式下的 SQL 确认。

    Attributes:
        config: MySQL 配置字典。
        dev_confirm: 开发模式下是否要求用户确认 UPDATE 操作。
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        """初始化 MySQL 连接。

        Args:
            config: MySQL 配置字典，包含 host、port、username、password、database、table、dev_confirm。

        Raises:
            pymysql.Error: 连接失败时抛出。
        """
        self.host = config["host"]
        self.port = config["port"]
        self.username = config["username"]
        self.password = config["password"]
        self.database = config["database"]
        self.table = config["table"]
        self.dev_confirm = config.get("dev_confirm", True)

        self._connection: Optional[pymysql.Connection] = None
        try:
            self._connect()
        except pymysql.Error:
            # 启动时连接失败不抛异常，后续任务执行时自动重连
            logger.warning("MySQL 初始连接失败，将在任务执行时自动重连")

    def _connect(self) -> None:
        """建立 MySQL 连接。"""
        try:
            self._connection = pymysql.connect(
                host=self.host,
                port=self.port,
                user=self.username,
                password=self.password,
                database=self.database,
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True,
                connect_timeout=20,
                read_timeout=60,
                write_timeout=60
            )
            logger.info(f"MySQL 连接成功: {self.host}:{self.port}/{self.database}")
        except pymysql.Error as e:
            logger.error(f"MySQL 连接失败: {self.host}:{self.port}/{self.database} - {e}")
            raise

    def _ensure_connection(self) -> None:
        """确保连接可用，断开时自动重连。"""
        if self._connection is None or not self._connection.open:
            logger.warning("MySQL 连接已断开，尝试重连...")
            self._connect()
        else:
            # 检测连接是否存活
            try:
                self._connection.ping(reconnect=True)
            except pymysql.Error:
                logger.warning("MySQL 连接不可用，尝试重连...")
                self._connect()

    def fetch_new_records(self) -> List[Dict[str, Any]]:
        """查询 expire_date_ai = 'new' 的记录。

        Returns:
            记录列表，每条记录包含 driver_id、drive_license_no、expire_date、expire_date_ai。
        """
        self._ensure_connection()
        sql = (
            f"SELECT driver_id, drive_license_no, expire_date, expire_date_ai "
            f"FROM {self.table} WHERE expire_date_ai = 'new'"
        )
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(sql)
                records = cursor.fetchall()
            logger.info(f"查询到 {len(records)} 条待处理记录")
            return records
        except pymysql.Error as e:
            logger.error(f"查询记录失败: {e}")
            return []

    def update_expiry_date(self, driver_id: Any, expire_date_ai: str) -> bool:
        """更新单条记录的 expire_date_ai 字段。

        开发模式下会打印 SQL 并等待用户输入 y 确认。

        Args:
            driver_id: 人员 ID，作为 WHERE 条件。
            expire_date_ai: 新的 expire_date_ai 值。

        Returns:
            是否更新成功。
        """
        self._ensure_connection()
        sql = f"UPDATE {self.table} SET expire_date_ai = %s WHERE driver_id = %s"
        params = (expire_date_ai, driver_id)

        # 开发模式：打印 SQL 并要求确认
        if self.dev_confirm:
            logger.info(f"[开发模式] 即将执行 SQL:")
            logger.info(f"  {sql}")
            logger.info(f"  参数: {params}")
            confirm = input("确认执行? (y/n): ").strip().lower()
            if confirm != "y":
                logger.info("用户取消执行")
                return False

        try:
            with self._connection.cursor() as cursor:
                affected = cursor.execute(sql, params)
            if affected > 0:
                logger.info(f"更新成功: driver_id={driver_id}, expire_date_ai='{expire_date_ai}'")
                return True
            else:
                logger.warning(f"更新无影响行: driver_id={driver_id} 可能不存在")
                return False
        except pymysql.Error as e:
            logger.error(f"更新失败: driver_id={driver_id} - {e}")
            return False

    def close(self) -> None:
        """关闭 MySQL 连接。"""
        if self._connection and self._connection.open:
            try:
                self._connection.close()
                logger.info("MySQL 连接已关闭")
            except pymysql.Error as e:
                logger.warning(f"关闭 MySQL 连接时出错: {e}")
