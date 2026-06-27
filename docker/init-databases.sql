-- 虚拟机 MySQL 初始化脚本（在 VM 上执行，创建 meta/dw 库与 finance_admin 账号）
-- 用法（在虚拟机或有 mysql 客户端的机器上）：
--   mysql -h 127.0.0.1 -u root -p < docker/init-databases.sql
--
-- 说明：
--   dw 库名使用 finance（与 finance-data 的 sql/finance.sql 一致）
--   meta 库用于问数元数据（table_info / column_info / metric_info）
--   执行本脚本后，在 Windows 宿主机运行 init_db.py 灌入金融数仓数据

SET NAMES utf8mb4;

-- 1. 创建业务账号（允许从 Windows 宿主机远程连接）
CREATE USER IF NOT EXISTS 'finance_admin'@'%' IDENTIFIED BY 'finance_126';

-- 2. 创建数据库
CREATE DATABASE IF NOT EXISTS finance
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci
    COMMENT '金融数仓 dw：92 张业务表';

CREATE DATABASE IF NOT EXISTS meta
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci
    COMMENT '问数元数据库：表/字段/指标语义信息';

-- 3. 授权
GRANT ALL PRIVILEGES ON finance.* TO 'finance_admin'@'%';
GRANT ALL PRIVILEGES ON meta.* TO 'finance_admin'@'%';

FLUSH PRIVILEGES;
