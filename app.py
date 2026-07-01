# app.py

from flask import Flask, render_template, request, jsonify, send_file
import pymysql
from decimal import Decimal
from config import DB_CONFIG
import pandas as pd
import io

app = Flask(__name__)


# ============ 数据库连接 ============

def get_db():
    return pymysql.connect(**DB_CONFIG, cursorclass=pymysql.cursors.DictCursor)


def query_all(sql, params=None):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()
    finally:
        conn.close()


def query_one(sql, params=None):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()
    finally:
        conn.close()


def execute(sql, params=None):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            conn.commit()
            return cur.lastrowid
    finally:
        conn.close()


# JSON 序列化兼容 Decimal
class DecimalEncoder:
    @staticmethod
    def default(obj):
        if isinstance(obj, Decimal):
            return float(obj)
        raise TypeError


app.json.ensure_ascii = False


# ============ 页面 ============

@app.route('/')
def index():
    return render_template('index.html')


# ============ API ============

# 查询所有月份 + 对应的批次
@app.route('/api/salary', methods=['GET'])
def get_salary_list():
    months = query_all("""
        SELECT id, record_month, actual_month, tax_display_month, tax_salary, social_insurance, declared_tax, note, created_at
        FROM salary_monthly
        ORDER BY actual_month DESC
    """)

    result = []
    for m in months:
        batches = query_all("""
            SELECT id, batch_no, amount, paid_date, method, note
            FROM salary_payments
            WHERE salary_month_id = %s
            ORDER BY batch_no
        """, (m['id'],))

        tax_salary = float(m['tax_salary']) if m['tax_salary'] is not None else None
        social_ins = float(m['social_insurance'])
        declared_tax = float(m['declared_tax']) if m['declared_tax'] is not None else None
        actual = (tax_salary or 0) - social_ins - (declared_tax or 0)
        paid = sum(float(b['amount']) for b in batches)
        remain = round(actual - paid, 2)

        result.append({
            'id': m['id'],
            'recordMonth': m['record_month'],
            'actualMonth': m['actual_month'],
            'taxDisplayMonth': m['tax_display_month'],
            'taxSalary': tax_salary,
            'socialInsurance': social_ins,
            'declaredTax': declared_tax,
            'actualAmount': actual,
            'totalPaid': paid,
            'remaining': remain,
            'note': m['note'],
            'batches': [{
                'id': b['id'],
                'batchNo': b['batch_no'],
                'amount': float(b['amount']),
                'paidDate': b['paid_date'].strftime('%Y-%m-%d') if b['paid_date'] else None,
                'method': b['method'],
            } for b in batches],
        })

    return jsonify(result)


# 新增月份
@app.route('/api/salary', methods=['POST'])
def add_salary_month():
    data = request.json
    record_month = data.get('recordMonth') or None
    actual_month = data.get('actualMonth') or None
    tax_display_month = data.get('taxDisplayMonth') or None
    tax_salary = data.get('taxSalary') if data.get('taxSalary') not in (None, '') else None
    declared_tax = data.get('declaredTax') or None
    social_ins = data.get('socialInsurance', 0)
    note = data.get('note', '')

    if not actual_month:
        return jsonify({'error': '实际工资月份必填'}), 400

    # record_month 未填时用 actual_month 兜底
    if not record_month:
        record_month = actual_month

    try:
        month_id = execute(
            "INSERT INTO salary_monthly (record_month, actual_month, tax_display_month, tax_salary, declared_tax, social_insurance, note) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (record_month, actual_month, tax_display_month, tax_salary, declared_tax, social_ins, note)
        )
        return jsonify({'id': month_id, 'message': '已保存'})
    except pymysql.IntegrityError:
        return jsonify({'error': '该月份已存在'}), 409


# 编辑月份
@app.route('/api/salary/<int:month_id>', methods=['PUT'])
def update_salary_month(month_id):
    data = request.json
    record_month = data.get('recordMonth') or None
    actual_month = data.get('actualMonth') or None
    tax_display_month = data.get('taxDisplayMonth') or None
    tax_salary = data.get('taxSalary') if data.get('taxSalary') not in (None, '') else None
    declared_tax = data.get('declaredTax') if data.get('declaredTax') not in (None, '') else None
    social_ins = data.get('socialInsurance', 0)
    note = data.get('note', '')

    if not actual_month:
        return jsonify({'error': '实际工资月份必填'}), 400

    if not record_month:
        record_month = actual_month

    execute(
        "UPDATE salary_monthly SET record_month=%s, actual_month=%s, tax_display_month=%s, "
        "tax_salary=%s, declared_tax=%s, social_insurance=%s, note=%s WHERE id=%s",
        (record_month, actual_month, tax_display_month, tax_salary, declared_tax, social_ins, note, month_id)
    )
    return jsonify({'message': '已更新'})


# 删除月份
@app.route('/api/salary/<int:month_id>', methods=['DELETE'])
def delete_salary_month(month_id):
    execute("DELETE FROM salary_monthly WHERE id = %s", (month_id,))
    return jsonify({'message': '已删除'})


# 新增发放批次
@app.route('/api/salary/<int:month_id>/payment', methods=['POST'])
def add_payment(month_id):
    data = request.json
    amount = data.get('amount')
    paid_date = data.get('paidDate')
    method = data.get('method', '')
    note = data.get('note', '')

    if not amount or not paid_date:
        return jsonify({'error': '金额和日期必填'}), 400

    # 自动算 batch_no
    last = query_one(
        "SELECT COALESCE(MAX(batch_no), 0) AS max_no FROM salary_payments WHERE salary_month_id = %s",
        (month_id,)
    )
    batch_no = last['max_no'] + 1

    payment_id = execute(
        "INSERT INTO salary_payments (salary_month_id, batch_no, amount, paid_date, method, note) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (month_id, batch_no, amount, paid_date, method, note)
    )

    return jsonify({'id': payment_id, 'batchNo': batch_no, 'message': f'第{batch_no}批已记录'})


# 删除某笔发放
@app.route('/api/payment/<int:payment_id>', methods=['DELETE'])
def delete_payment(payment_id):
    execute("DELETE FROM salary_payments WHERE id = %s", (payment_id,))
    return jsonify({'message': '已删除'})


# 统计汇总
@app.route('/api/salary/summary', methods=['GET'])
def get_summary():
    row = query_one("""
        SELECT
            COUNT(*) AS month_count,
            -- 已申报：tax_salary 不为空的月份
            COALESCE(SUM(CASE WHEN tax_salary IS NOT NULL
                THEN tax_salary - social_insurance - COALESCE(declared_tax, 0)
                ELSE 0 END), 0) AS total_actual,
            -- 已申报月份的已发放
            COALESCE((
                SELECT SUM(sp.amount)
                FROM salary_payments sp
                JOIN salary_monthly sm ON sp.salary_month_id = sm.id
                WHERE sm.tax_salary IS NOT NULL
            ), 0) AS filed_paid,
            -- 未申报月份的已发放
            COALESCE((
                SELECT SUM(sp.amount)
                FROM salary_payments sp
                JOIN salary_monthly sm ON sp.salary_month_id = sm.id
                WHERE sm.tax_salary IS NULL
            ), 0) AS unfiled_paid
        FROM salary_monthly
    """)

    total_actual = float(row['total_actual'])
    filed_paid = float(row['filed_paid'])
    unfiled_paid = float(row['unfiled_paid'])

    return jsonify({
        'monthCount': row['month_count'],
        'totalActual': total_actual,
        'filedPaid': filed_paid,
        'unfiledPaid': unfiled_paid,
        'totalRemaining': round(total_actual - filed_paid, 2),
    })


def _build_export_data():
    """构建导出用的汇总和明细数据"""
    months = query_all("""
        SELECT id, record_month, actual_month, tax_display_month,
               tax_salary, social_insurance, declared_tax, note
        FROM salary_monthly ORDER BY actual_month DESC
    """)

    summary_rows = []
    detail_rows = []

    for m in months:
        tax_salary = float(m['tax_salary']) if m['tax_salary'] is not None else None
        social_ins = float(m['social_insurance'])
        declared_tax = float(m['declared_tax']) if m['declared_tax'] is not None else None
        actual = (tax_salary or 0) - social_ins - (declared_tax or 0)

        batches = query_all("""
            SELECT batch_no, amount, paid_date, method
            FROM salary_payments WHERE salary_month_id = %s ORDER BY batch_no
        """, (m['id'],))

        paid = sum(float(b['amount']) for b in batches)
        remain = round(actual - paid, 2)
        pct = (paid / actual * 100) if actual > 0 else 0
        status = '已结清' if pct >= 100 else ('部分发放' if pct > 0 else '未发放')

        summary_rows.append({
            '实际月份': m['actual_month'] or '',
            '个税系统月': m['tax_display_month'] or '',
            '个税申报月': m['record_month'] or '',
            '个税上报工资': tax_salary if tax_salary is not None else '未申报',
            '社保扣除': social_ins,
            '已申报税额': declared_tax if declared_tax is not None else '',
            '实际应发': actual,
            '已发放': paid,
            '剩余': remain,
            '状态': status,
            '备注': m['note'] or '',
        })

        for b in batches:
            detail_rows.append({
                '实际月份': m['actual_month'] or '',
                '批次': f"第{b['batch_no']}批",
                '金额': float(b['amount']),
                '发放日期': b['paid_date'].strftime('%Y-%m-%d') if b['paid_date'] else '',
                '发放方式': b['method'] or '',
            })

    return summary_rows, detail_rows


# 导出 Excel
@app.route('/api/export/xlsx')
def export_xlsx():
    summary_rows, detail_rows = _build_export_data()
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        pd.DataFrame(summary_rows).to_excel(writer, sheet_name='月度汇总', index=False)
        pd.DataFrame(detail_rows).to_excel(writer, sheet_name='发放明细', index=False)
    output.seek(0)
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='薪资追踪.xlsx'
    )


# 导出 CSV
@app.route('/api/export/csv')
def export_csv():
    summary_rows, _ = _build_export_data()
    output = io.StringIO()
    pd.DataFrame(summary_rows).to_csv(output, index=False, encoding='utf-8-sig')
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        mimetype='text/csv; charset=utf-8',
        as_attachment=True,
        download_name='薪资追踪.csv'
    )


if __name__ == '__main__':
    app.run(debug=True, port=5000)