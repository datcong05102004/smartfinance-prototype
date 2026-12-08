import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1440,'height':1100},device_scale_factor=1)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:18085')
    page.get_by_label('Email').fill('demo104@smartfinance.test')
    page.screenshot(path=str(ROOT/'evidence'/'01-login.png'),full_page=True)
    page.get_by_role('button',name='Đăng nhập',exact=True).click()
    page.get_by_text('Thêm giao dịch',exact=True).wait_for()
    page.get_by_role('button',name='Khoản thu',exact=True).click()
    page.get_by_label('Số tiền (VND)').fill('500000')
    page.get_by_label('Ghi chú').fill('Lương làm thêm – dữ liệu mẫu')
    page.get_by_role('button',name='Lưu giao dịch',exact=True).click()
    page.get_by_role('status').wait_for()
    page.get_by_role('button',name='Khoản chi',exact=True).click()
    page.get_by_label('Số tiền (VND)').fill('150000')
    page.get_by_label('Ghi chú').fill('Ăn uống trong tuần – dữ liệu mẫu')
    page.get_by_role('button',name='Lưu giao dịch',exact=True).click()
    page.get_by_text('Ăn uống trong tuần – dữ liệu mẫu',exact=True).wait_for()
    page.screenshot(path=str(ROOT/'evidence'/'02-transactions-desktop.png'),full_page=True)
    page.get_by_label('Lọc giao dịch').select_option('EXPENSE')
    page.wait_for_function("document.querySelector('.history .muted').textContent.startsWith('1 giao dịch')")
    page.screenshot(path=str(ROOT/'evidence'/'03-filter-expense.png'),full_page=True)
    page.get_by_label('Số tiền (VND)').fill('0')
    assert not page.get_by_label('Số tiền (VND)').evaluate('(el)=>el.checkValidity()')
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(ROOT/'evidence'/'04-mobile.png'),full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors,errors
    (ROOT/'evidence'/'ui.json').write_text(json.dumps({'login':True,'income_and_expense_saved':True,'expense_filter':True,'zero_amount_blocked_by_browser':True,'mobile_no_horizontal_overflow':True,'page_errors':errors,'scope':'Chromium desktop 1440px and mobile viewport 390px; synthetic user104'},ensure_ascii=False,indent=2),encoding='utf-8')
    browser.close()
print('UI checks passed; screenshots saved.')
