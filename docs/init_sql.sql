-- init_db.sql

CREATE DATABASE IF NOT EXISTS salary_tracker
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_unicode_ci;

USE salary_tracker;

-- 月度工资主表
CREATE TABLE IF NOT EXISTS salary_monthly (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    record_month    VARCHAR(7)    DEFAULT NULL COMMENT '个税申报月 如 2026-01',
    actual_month    VARCHAR(7)    NOT NULL COMMENT '实际工资月份 如 2025-11',
    tax_display_month VARCHAR(7)  DEFAULT NULL COMMENT '个税系统内对应月份 如 2025-12',
    tax_salary      DECIMAL(12,2) DEFAULT NULL COMMENT '个税上报工资（可选）',
    declared_tax    DECIMAL(12,2) DEFAULT NULL COMMENT '已申报税额',
    social_insurance DECIMAL(12,2) DEFAULT 0.00 COMMENT '社保扣除',
    note            VARCHAR(255)  DEFAULT NULL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uk_actual_month (actual_month)
) COMMENT '月度工资主表';

-- 发放批次表
CREATE TABLE IF NOT EXISTS salary_payments (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    salary_month_id INT           NOT NULL,
    batch_no        INT           NOT NULL COMMENT '第几批',
    amount          DECIMAL(12,2) NOT NULL COMMENT '发放金额',
    paid_date       DATE          NOT NULL COMMENT '发放日期',
    method          VARCHAR(50)   DEFAULT NULL COMMENT '发放方式',
    note            VARCHAR(255)  DEFAULT NULL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (salary_month_id) REFERENCES salary_monthly(id) ON DELETE CASCADE,
    UNIQUE KEY uk_batch (salary_month_id, batch_no)
) COMMENT '发放批次表';