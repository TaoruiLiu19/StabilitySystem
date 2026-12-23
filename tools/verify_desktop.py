"""Exercise the real Windows workbench with isolated model and export files."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from traceback import print_exc
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class DesktopAcceptance:
    def __init__(self, folder):
        self.folder = folder
        self.window = None
        self.api = None
        self.files = []
        self.model_path = None
        self.passed = False

    def choose_file(self, kind, directory='', save_filename='', file_types=()):
        if not save_filename:
            return (str(self.model_path),) if self.model_path else None
        path = self.folder / Path(save_filename).name
        self.files.append(path)
        if path.suffix=='.stab_model':
            self.model_path = path
        return (str(path),)

    def confirm_overwrite(self, title, message):
        # The hidden test window can only consent to the selected test model.
        target = self.model_path
        if (title != '替换已有模型' or not target or target not in self.files
                or target.resolve().parent != self.folder.resolve()
                or not target.is_file() or target.name not in message):
            raise AssertionError(f'意外确认请求 {title} {message}')
        print('通过 · 确认覆盖验收目录的模型',target.name,flush=True)
        return True

    def wait_for(self, condition, label, timeout=15):
        deadline = monotonic()+timeout
        while monotonic()<deadline:
            if condition():
                return
            sleep(.08)
        raise ValueError(label)

    def wait_js(self, expression, label, timeout=15):
        self.wait_for(lambda: self.window.evaluate_js(expression), label, timeout)

    def click(self, selector):
        self.window.evaluate_js(f'document.querySelector({json.dumps(selector)}).click(); true')

    def fill(self, selector, value):
        self.wait_js(f"(()=>{{const field=document.querySelector({json.dumps(selector)});"
                     f"if(!field)return false;field.value={json.dumps(value)};"
                     "field.dispatchEvent(new Event('input',{bubbles:true}));return true;})()",
                     f'输入控件未就绪：{selector}')

    def saved(self, suffix, timeout=20):
        self.wait_for(lambda: any(path.name.endswith(suffix) and path.is_file() for path in self.files),
                      f'未保存验收文件 {suffix}', timeout)
        return next(path for path in self.files if path.name.endswith(suffix))

    def load_lesson(self, title):
        self.click('#open-practice')
        button = ("[...document.querySelectorAll('#practice-list [data-practice]')]"
                  f".find(item=>item.textContent.includes({json.dumps(title)}))")
        self.wait_js(f'Boolean({button})',f'未找到练习 {title}')
        self.window.evaluate_js(f'{button}.click(); true')
        self.click('#practice-load')
        loaded = ("(!editor.projectBusy && !document.querySelector('#practice-dialog').open && "
                  f"document.querySelector('#practice-notice-title').textContent.includes({json.dumps(title)}))")
        self.wait_js(f"document.querySelector('#project-unsaved').open || {loaded}",
                     '等待切换练习或保存确认超时')
        if self.window.evaluate_js("document.querySelector('#project-unsaved').open"):
            self.click('#project-unsaved button[value=save]')
        self.wait_js(loaded, f'未载入练习 {title}')

    def check_core_drawings(self, title, subtitle):
        from hashlib import sha256
        from io import BytesIO
        from zipfile import ZipFile
        from PIL import Image
        from tools.verify_delivery import check_png, require

        js = self.window.evaluate_js
        self.click('#result-tab-drawings')
        expected = ['编点图', '几何校核图', '受力与载荷图']
        names = js("Array.from(document.querySelectorAll('.drawing-tabs [data-drawing]'))"
                   ".filter(x=>!x.hidden).map(x=>x.textContent)")
        require(names[:3] == expected, f'{title}：基础图菜单名称或顺序错误：{names}')
        preview = []
        for kind, name in zip(('support', 'geometry', 'forces'), expected):
            self.click(f'[data-drawing="{kind}"]')
            self.wait_js("document.querySelector('#drawing-image').naturalWidth>0 && "
                         "!document.querySelector('#drawing-png').disabled", f'{title}：{name}未显示')
            require(js("document.querySelector('#drawing-title').textContent") == name,
                    f'{title}：{name}的主标题不一致')
            offset = len(self.files)
            self.click('#drawing-png')
            self.wait_for(lambda: len(self.files)>offset and self.files[offset].is_file(),
                          f'{title}：{name}未从预览保存')
            data = self.files[offset].read_bytes()
            check_png(data, name)
            preview.append(data)
        require(js("document.querySelector('#drawing-description').textContent") == subtitle,
                f'{title}：受力与载荷副标题不一致')
        offset = len(self.files)
        self.click('#review-export')
        self.wait_for(lambda: len(self.files)>offset and self.files[offset].is_file(),
                      f'{title}：复核资料未保存', timeout=60)
        with ZipFile(self.files[offset]) as package:
            archive_names = ['图纸/编点图.png', '图纸/几何校核图.png', '图纸/稳定性受力图.png']
            require([name for name in package.namelist() if name in archive_names] == archive_names,
                    f'{title}：归档基础图顺序错误')
            archived = [package.read(name) for name in archive_names]
            # CAD may emit non-visual metadata; check decoded pixels if encodings differ.
            def pixels(data):
                with Image.open(BytesIO(data)) as image:
                    return image.size, image.convert('RGB').tobytes()
            require(all(a == b or pixels(a) == pixels(b) for a,b in zip(preview, archived)),
                    f'{title}：页面预览与复核包图纸不一致')
            require(len({sha256(data).hexdigest() for data in archived}) == 3,
                    f'{title}：编点、几何、受力图必须独立')
            with ZipFile(BytesIO(package.read('计算报告.docx'))) as report:
                media = {report.read(name) for name in report.namelist() if name.startswith('word/media/')}
            require(all(data in media for data in archived), f'{title}：Word 与归档 PNG 字节不一致')
        print(f'通过 · {title}：{" → ".join(names[:3])}；预览和归档一致；Word 逐图字节一致；'
              f'几何 SHA-256 {sha256(archived[1]).hexdigest()}', flush=True)

    def check_issue(self, key, message='', *, jump=True):
        self.click('#calculate')
        selector=f'[data-issue-key="{key}"]'
        query=f'document.querySelector({json.dumps(selector)})'
        self.wait_js(f"!document.querySelector('#input-checklist').hidden && "
                     f"{query}?.textContent.includes({json.dumps(message)})",
                     f'计算前清单未列出 {key}：{message}')
        if jump:
            self.click(selector)
            self.wait_js(f"!!document.querySelector('[data-field={key}]')", f'清单未定位到 {key}')

    @staticmethod
    def cross_slope_reference(lesson_name):
        from app.training import read_lessons
        lesson = read_lessons(ROOT / 'examples')[lesson_name]
        return next(row for row in lesson['checks'] if row['path'] == ['ak_deg'])

    def check_cross_slope(self, lesson_name):
        check = self.cross_slope_reference(lesson_name)
        expected = f"{check['value']:.{check['digits']}f} {check['unit']}"
        self.wait_js("!document.querySelector('#results-page').hidden && "
                     "document.querySelector('#result [data-result-key=ak_deg] strong')?.textContent"
                     f"==={json.dumps(expected)}", f"{lesson_name} 允许横坡与练习基准 {expected} 不一致")

    def check_restore_lifecycle(self):
        from app.project_recovery import ProjectRecovery
        from tools.verify_delivery import require
        source = ProjectRecovery(self.folder/'recovery')
        try:
            source.checkpoint({'case_name':'native draft'},0,'old')
        finally:
            source.close()
        js = self.window.evaluate_js
        js("""(()=>{
            const api=window.pywebview.api, confirm=api.confirm_recovery;
            api.confirm_recovery=async(...args)=>{
                api.confirm_recovery=confirm;
                await new Promise(resolve=>window.finishClaim=resolve);
                return confirm(...args);
            };
            openProjectRecovery();return true;
        })()""")
        self.wait_js("!recoveryLoading && !!selectedRecovery",'没有列出旧草稿')
        self.click('#recovery-restore')
        self.wait_js("typeof window.finishClaim==='function'",'未进入接管阶段')
        require(js("recoveryDialog.open && editor.projectBusy"),'接管未结束已开放表单')
        js("window.finishClaim();true")
        self.wait_js("!editor.projectBusy && !recoveryDialog.open && editor.changed && "
                     "editor.model.case_name==='native draft'",'草稿未恢复')
        self.fill('#field-case_name','after-claim')
        self.click('#save')
        self.wait_js("!editor.projectBusy && !editor.changed",'恢复副本未保存')
        require(self.model_path and json.loads(self.model_path.read_bytes())['case_name']=='after-claim',
                '恢复草稿后编辑内容未写入副本')
        require(not list((self.folder/'recovery').glob('*.json')),'已保存副本留下重复草稿')
        self.click('#new-model')
        self.wait_js('!editor.projectBusy && !editor.projectLocation','未解除临时文件绑定')
        self.files.clear()
        self.model_path = None
        print('通过 · WebView2 草稿接管、编辑和保存副本',flush=True)

    def check_close_edit(self):
        """Delay draft cleanup and intercept only the final window destruction."""
        from tools.verify_delivery import require
        js = self.window.evaluate_js
        js("""(()=>{
            const api=window.pywebview.api, clear=api.clear_recovery;
            api.clear_recovery=async()=>{
                api.clear_recovery=clear;
                await new Promise(resolve=>window.releaseClear=resolve);
                return clear();
            };return true;
        })()""")
        with patch.object(self.api, '_answer_close') as decision:
            require(self.api._on_closing() is False, '关闭请求没有等待页面决定')
            self.wait_js("typeof window.releaseClear==='function'", '没有进入草稿清理')
            self.fill('#field-case_name','late-edit')
            js("window.releaseClear();true")
            self.wait_for(lambda:decision.called,'没有收到关闭决定')
            decision.assert_called_once_with(False)
        self.api._answer_close(False)
        require(js("editor.changed && editor.model.case_name==='late-edit'"), '关闭期间的新输入丢失')
        self.wait_for(lambda:any(json.loads(p.read_bytes())['model']['case_name']=='late-edit'
                                 for p in (self.folder/'recovery').glob('*.json')), '没有保留新输入的草稿')
        self.click('#new-model')
        self.wait_js('projectDialog.open','新输入未要求保存')
        self.click('#project-unsaved button[value=discard]')
        self.wait_js('!editor.projectBusy && !editor.changed','验收工程未清空')
        print('通过 · WebView2 关闭期间继续编辑会取消关闭并保存草稿',flush=True)

    def check_failed_handoff(self):
        from tools.verify_delivery import require
        js = self.window.evaluate_js
        drafts = self.folder/'recovery'
        self.fill('#field-case_name','safe copy')
        self.wait_for(lambda:any(json.loads(p.read_bytes())['model']['case_name']=='safe copy'
                                 for p in drafts.glob('*.json')), '原始草稿未落盘')
        original, = drafts.glob('*.json')
        before = original.read_bytes()
        with patch.object(self.api._recovery,'checkpoint',side_effect=PermissionError('handoff failed')) as fail:
            js("""window.beforeFailure=true;
                const field=document.querySelector('#field-case_name');
                field.value='latest edit';field.dispatchEvent(new Event('input',{bubbles:true}));
                setTimeout(()=>location.reload(),0);true""")
            self.wait_for(lambda:fail.called,'没有触发移交故障')
            self.wait_js("!window.beforeFailure && !!window.pywebview?.api && bridgeConnected && "
                         "!!document.querySelector('#project-file-status').textContent",'移交异常没有反馈')
        require(js("editor.changed && editor.model.case_name==='latest edit' && !editor.projectLocation"),
                '移交写入失败后最新输入没有作为未保存工程接管')
        with patch.object(self.api,'_answer_close') as decision:
            self.api._on_closing()
            self.wait_js('projectDialog.open','未提示保存最新修改')
            self.click('#project-unsaved button[value=keep]')
            self.wait_for(lambda:decision.called,'没有收到取消关闭回执')
            decision.assert_called_once_with(False)
        self.api._answer_close(False)
        require(original.read_bytes()==before,'移交失败破坏旧草稿')
        self.click('#save')
        self.wait_js('!editor.changed && !editor.projectBusy','移交失败后的手动保存未完成')
        require(self.model_path and json.loads(self.model_path.read_bytes())['case_name']=='latest edit',
                '最新工程没有保存')
        require(original.read_bytes()==before and js('!sessionStorage.getItem(reloadDraftKey)'),
                '保存后旧稿丢失或存在重复暂存')
        self.api._recovery.discard(original.stem)
        self.click('#new-model')
        self.wait_js('!editor.projectBusy && !editor.projectLocation','未解除移交测试绑定')
        self.model_path = None
        self.files.clear()
        print('通过 · WebView2 移交失败保留旧稿，最新编辑可取消关闭并另存',flush=True)

    def check_dirty_reload(self):
        from tools.verify_delivery import require
        js = self.window.evaluate_js
        self.fill('#field-case_name','first')
        previous_page = js('recoveryPage[0]')
        drafts = self.folder/'recovery'
        self.wait_for(lambda:any(json.loads(p.read_bytes())['model']['case_name']=='first'
                                 for p in drafts.glob('*.json')), '没有生成初始草稿')
        require(js("""(()=>{
            const field=document.querySelector('#field-case_name');
            field.value='newest';field.dispatchEvent(new Event('input',{bubbles:true}));
            window.wasEditing=true;
            setTimeout(()=>location.reload(),0);
            return editor.changed && editor.model.case_name==='newest' && recoveryTimer!==undefined;
        })()"""), '没有在写入草稿前重载')
        self.wait_js("!window.wasEditing && !!window.pywebview?.api && bridgeConnected && "
                     "recoveryDialog.open && !recoveryLoading", '重载后没有可恢复的草稿')
        require(js("recoveryItems.length===1 && recoveryItems[0].title==='newest'"),
                '重载丢失最后一次编辑或留下重复草稿')
        require(previous_page and js('recoveryPage[0]') != previous_page, '重载后未更换页面标识')
        before = {p.name:p.read_bytes() for p in drafts.glob('*.json')}
        # Deliver two requests from the original page after the new page owns the bridge.
        require('error' in self.api.write_recovery({'case_name':'older'},0,'',previous_page),
                '接受了重载前的延迟写入')
        require('error' in self.api.clear_recovery(previous_page),'接受了重载前的延迟清理')
        require('error' in self.api.project_ui_ready(None,previous_page),'旧页面重新取得草稿控制权')
        require(self.api._page_id == js('recoveryPage[0]'),'迟到初始化改变了页面归属')
        require(before == {p.name:p.read_bytes() for p in drafts.glob('*.json')},'延迟请求改变了移交草稿')
        self.click('#recovery-restore')
        self.wait_js("!editor.projectBusy && editor.changed && editor.model.case_name==='newest'",
                     '未恢复重载前最后一次编辑')
        self.click('#new-model')
        self.wait_js('projectDialog.open','恢复后没有提示保存')
        self.click('#project-unsaved button[value=discard]')
        self.wait_js('!editor.projectBusy && !editor.changed','验收工程未清空')
        self.wait_for(lambda:not list(drafts.glob('*.json')), '重载草稿清理失败')
        print('通过 · WebView2 自动保存前重载保留最后一次编辑', flush=True)

    def check_reload_save(self):
        """Keep the native bridge alive while replacing the real WebView2 document."""
        from tools.verify_delivery import require
        original = self.folder/'before-reload.stab_model'
        source = next((ROOT/'examples').glob('*3-1*.stab_model')).read_bytes()
        original.write_bytes(source)
        self.model_path = original
        self.click('#open-model')
        self.wait_js("!editor.projectBusy && editor.projectLocation?.name==='before-reload.stab_model'",
                     '未绑定重载前的临时工程')
        self.window.evaluate_js("window.beforeReload=true; setTimeout(()=>location.reload(),30);true")
        self.wait_js("!window.beforeReload && !!window.pywebview?.api?.preview_project && bridgeConnected && !!document.querySelector('#field-case_name')",
                     'WebView2 页面重载失败')
        self.fill('#field-case_name','after-reload')
        self.window.evaluate_js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'s',ctrlKey:true}));true")
        self.wait_js("!editor.projectBusy && !editor.changed", '重载后保存未完成')
        require(original.read_bytes()==source, '重载后 Ctrl+S 覆盖了原工程')
        require(self.model_path != original and json.loads(self.model_path.read_bytes())['case_name']=='after-reload',
                '重载后未选择新的保存目标')
        self.click('#new-model')
        self.wait_js("!editor.projectBusy && !editor.projectLocation && !editor.model.case_name", '工程未清空')
        self.files.clear()
        self.model_path = None
        print('通过 · WebView2 重载后 Ctrl+S 保留原工程', flush=True)

    def check(self):
        import ezdxf
        from backend.review_archive import verify_review_archive
        from tools.verify_delivery import check_png, require

        js = self.window.evaluate_js
        self.wait_js("Boolean(document.querySelector('#project-file-status')) && "
                     "typeof window.pywebview?.api?.project_ui_ready==='function'",
                     '桌面桥接未加载')
        require(js("!document.querySelector('#input-page').hidden"), '桌面启动后未进入参数页')
        self.check_reload_save()
        self.check_dirty_reload()
        self.check_close_edit()
        self.check_restore_lifecycle()
        self.check_failed_handoff()
        if '--reload-only' in sys.argv:
            return
        self.click('#next')
        self.wait_js("!!document.querySelector('#field-m1_t')", '未填项目名称阻塞自由切页')
        self.check_issue('case_name')
        require(js("document.activeElement.id==='field-case_name'"),'清单未定位到项目名称')
        self.load_lesson('平板挂车 · 两点在前')
        self.click('[data-page="7"]')
        self.wait_js("document.querySelector('#field-k1')?.readOnly && document.querySelector('#field-k1').value==='3'", '倾覆系数未固定为 3')
        self.click('[data-page="0"]')
        self.wait_js("!!document.querySelector('#field-case_revision')", '未返回工程信息页')
        print('通过 · 免登录启动、空白录入拦截与算例载入', flush=True)

        if not js("document.querySelector('.case-documents').open"):
            self.click('.case-documents summary')
        self.fill('#field-case_revision', 'QA-031 R1')
        self.fill('#field-case_vehicle_source', '练习车辆限值表 QA-01')

        self.click('[data-page="2"]')
        self.wait_js("Boolean(document.querySelector('#field-trailer_outline_enabled'))", '挂车参数页未打开')
        self.fill('#field-trailer_outline_enabled', 'true')
        self.click('#next')
        self.wait_js("!!document.querySelector('#field-mode')", '未填外廓阻塞切页')
        self.check_issue('trailer_front_overhang_m')
        self.fill('#field-trailer_front_overhang_m', '.75')
        self.fill('#field-trailer_rear_overhang_m', '1.25')
        self.fill('#field-trailer_outline_width_m', '1.5')
        self.check_issue('trailer_outline_width_m','不得小于')
        self.fill('#field-trailer_outline_width_m', '3.2')
        self.click('#next')
        self.wait_js("Boolean(document.querySelector('#field-mode'))", '外廓尺寸有效时无法进入编点页')

        self.click('#save')
        path = self.saved('.stab_model')
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        require(data['k1']==3,'保存的模型未采用 k1=3')
        require(data['training_case']=='例3-1_平板挂车_两点在前','验收模型缺少正确的案例标识')
        require(data['case_revision']=='QA-031 R1' and data['case_vehicle_source']=='练习车辆限值表 QA-01',
                '保存的模型缺少方案版本或车辆资料出处')
        require(data['trailer_outline_enabled'] is True and float(data['trailer_outline_width_m'])==3.2,
                '保存的模型缺少实测外廓尺寸')
        self.click('#calculate')
        self.check_cross_slope(data['training_case'])
        self.click('#result-tab-process')
        from config import SOLVER_VERSION
        self.wait_js("document.querySelector('[data-calculation-basis]')?.textContent.includes("
                     f"{json.dumps(SOLVER_VERSION)})", '计算过程缺少求解器版本')
        self.click('#result-tab-drawings')
        self.wait_js("!document.querySelector('#drawing-card').hidden && "
                     "document.querySelector('#drawing-image').naturalWidth>0",'编点图预览未生成')
        self.click('#drawing-png')
        png = self.saved('编点图.png')
        check_png(png.read_bytes(),png.name)
        self.click('#drawing-export')
        dxf = ezdxf.readfile(self.saved('编点图.dxf'))
        require(dxf.units==4 and not dxf.audit().errors and dxf.modelspace().query('DIMENSION'),
                '桌面 DXF 缺少有效的毫米尺寸标注')
        dimensions = {round(item.get_measurement()) for item in dxf.modelspace().query('DIMENSION')}
        require({18500,3200}<=dimensions, '编点 DXF 未标注 18500 × 3200 mm 的实测外廓')
        self.click('#review-export')
        review = verify_review_archive(self.saved('复核资料.zip',timeout=40))
        require(review['same_engine'] and review['replay']=='match', '桌面复核 ZIP 未通过文件或求解核验')
        print('通过 · 实测外廓逐页校验、计算结果、PNG/DXF 保存、复核 ZIP', flush=True)
        self.check_core_drawings('平板挂车 · 两点在前', '水平回路静载 · 单悬架法向荷载')

        self.click('#open-model')
        self.wait_js("!document.querySelector('#input-page').hidden", '保存的工程无法通过桌面重新打开')
        self.click('#calculate')
        self.check_cross_slope(data['training_case'])
        print('通过 · 保存、打开及重算', flush=True)

        self.load_lesson('三纵列 · 三回路')
        self.click('#calculate')
        self.wait_js("!document.querySelector('#results-page').hidden", '三纵列三回路未生成结果')
        self.check_core_drawings('三纵列 · 三回路', '水平回路静载 · 单悬架法向荷载')

        self.load_lesson('四纵列 · 停用第二轴线')
        self.click('#calculate')
        self.wait_js("!document.querySelector('#results-page').hidden && "
                     "document.querySelector('.axle-load-panel')",
                     '四纵列算例未显示逐轴载荷')
        self.click('.axle-load-panel summary')
        require(js("document.querySelector('#axle-load-data tbody tr:nth-child(2) .axle-load-total').textContent")
                =='0.00','停用轴线的合计未显示为零')
        self.click('#result-tab-engineering')
        self.wait_js("document.querySelectorAll('[data-beam-chart] img').length===5 && "
                     "[...document.querySelectorAll('[data-beam-chart] img')].every(img=>img.naturalWidth>0)",
                     '装载、受力、弯矩、切向力或变形图未生成', timeout=30)
        print('通过 · 四纵列停用轴与五张车架工程图', flush=True)

        self.load_lesson('例 3-3 措施后 · 两点在前')
        self.click('#calculate')
        current = '例3-3措施后_两点在前_关闭储能器'
        self.check_cross_slope(current)
        self.click('#result-tab-compare')
        self.model_path = ROOT/'examples'/'例3-3初算_一点在前_储能器开启.stab_model'
        original = self.model_path.read_bytes()
        project_status = js("document.querySelector('#project-file-status').textContent")
        self.click('#comparison-choose')
        after = self.cross_slope_reference(current)
        before = self.cross_slope_reference(self.model_path.stem)
        delta = after['value'] - before['value']
        # Lesson values are rounded separately. The UI subtracts full precision.
        tolerance = sum(.5 * 10**-row['digits'] for row in (after, before)) + 1e-9
        self.wait_js("!!document.querySelector('[data-comparison-metric=allowable_cross] td:last-child')",
                     '方案对比未显示允许横坡的变化量')
        shown = js("document.querySelector('[data-comparison-metric=allowable_cross] td:last-child').textContent")
        require(abs(float(shown)-delta) <= tolerance, '允许横坡变化量与两份练习基准不符')
        require(js("[...document.querySelectorAll('[data-comparison-metric=cross_check] td')].slice(0,2)"
                   ".every(cell=>cell.textContent==='不满足')"), '方案对比没有分别保留横坡判定')
        require(js("document.querySelector('#project-file-status').textContent")==project_status,
                '选取基准文件时变更了当前工程状态')
        self.click('#comparison-export')
        with self.saved('-方案对比.csv').open(encoding='utf-8-sig',newline='') as handle:
            comparison = next(row for row in csv.reader(handle) if len(row)>7 and row[1]=='允许横坡角')
        require(abs(float(comparison[7])-delta)<=tolerance and self.model_path.read_bytes()==original,
                '对比表存在计算偏差，或改变了基准文件')
        print('通过 · 选择基准、比较教材算例、保存对比表', flush=True)

        self.load_lesson('三纵列 · 分回路额定载荷')
        self.click('[data-page="3"]')
        self.wait_js("Boolean(document.querySelector('[data-circuit-rating=C]'))",'编点页缺少分回路额定载荷')
        self.fill('[data-circuit-rating=C]','0')
        self.check_issue('circuit_suspension_limits_kN','C 回路')
        self.fill('[data-circuit-rating=C]','125')
        self.click('#next')
        self.wait_js("Boolean(document.querySelector('#field-beam_enabled'))",'有效额定载荷无法进入下一页')
        self.click('#calculate')
        self.wait_js("document.querySelector('[data-circuit-rated=C]')?.textContent==='125.00' && "
                     "document.querySelector('.route-metrics')?.textContent.includes('121.9%')",'结果缺少 C 回路额定值及控制利用率')
        self.click('[data-export=route_csv]')
        with self.saved('路段工况明细.csv').open(encoding='utf-8-sig',newline='') as handle:
            rows = list(csv.DictReader(handle))
        controlling = next(row for row in rows if row['路段']=='桥头坡段' and row['工况']=='向右侧风')
        require(float(controlling['C 回路额定单悬架 / kN'])==125. and controlling['支承判定']=='超过额定载荷',
                '桌面路段 CSV 的额定值或判定错误')
        self.click('.route-metrics [data-route-drawing="1"]')
        self.wait_js("!document.querySelector('#drawing-card').hidden && "
                     "document.querySelector('#drawing-image').naturalWidth>0",'分回路额定载荷的力学工况图未生成')
        print('通过 · 回路额定载荷逐页校验、路段控制工况与 CSV',flush=True)

        self.load_lesson('三纵列 · 多路段工况对比')
        self.click('#calculate')
        self.wait_js("!document.querySelector('#results-page').hidden && Boolean(editor.result?.results.hydraulic.route_sections)",
                     '多路段算例未生成结果')
        self.click('#result-tab-drawings')
        self.click('[data-drawing="route_forces"]')
        self.wait_js("!document.querySelector('#drawing-route').parentElement.hidden && "
                     "document.querySelector('#drawing-route').options.length>=5",'桌面未列出所有已计算路段')
        noncontrol = js("(()=>{const q=editor.result.results.hydraulic.route_sections;"
                        "const names=new Set(['geometry','load','adhesion'].map(k=>q.summary[k]?.section));"
                        "return q.sections.findIndex(s=>!names.has(s.name))+1;})()")
        require(noncontrol>0, '多路段算例没有非控制路段可验收')
        js(f"(()=>{{const e=document.querySelector('#drawing-route');e.value='{noncontrol}';"
           "e.dispatchEvent(new Event('change'));return true;})()")
        self.wait_js(f"drawingSection==={noncontrol} && document.querySelector('#drawing-image').naturalWidth>0 && "
                     "!document.querySelector('#drawing-png').disabled",'桌面非控制路段图未绘制')
        require(js("document.querySelector('#drawing-title').textContent")== '道路工况图','非控制路段改变了图纸类别')
        self.click('#drawing-png')
        from PIL import Image
        with Image.open(self.saved(f'路段{noncontrol:02d}-力学工况图.png')) as image:
            require(image.info['Title'].startswith(f'第 {noncontrol} 路段 · '),
                    '下载的预览并非选中的非控制路段')
        self.click('#result-tab-overview')
        self.click('#export-result')
        calculated = json.loads(self.saved('-计算结果.json').read_text(encoding='utf-8-sig'))
        require('drawing_catalog' not in calculated and 'assessment' in calculated['results'],
                '桌面下载的计算 JSON 混入图纸目录或遗漏评级')
        print('通过 · 桌面可查看非控制路段，目录保留道路工况图类别',flush=True)

        self.load_lesson('四纵列 · 分位置机械限位')
        self.click('[data-page="3"]')
        stiffness = '[data-stop-property-row="1"][data-stop-property-key="stiffness_kN_mm"]'
        self.wait_js(f'Boolean(document.querySelector({json.dumps(stiffness)}))','编点页缺少分位置限位参数')
        self.fill(stiffness,'0')
        self.check_issue('collapse_stop_properties','第 2 行')
        self.fill(stiffness,'16')
        self.click('#next')
        self.wait_js("Boolean(document.querySelector('#field-beam_enabled'))",'已知限位参数未通过编点检查')
        self.click('#calculate')
        self.wait_js("document.querySelector('#settled-cases')?.textContent.includes('156.42') && "
                     "document.querySelector('#settled-cases')?.textContent.includes('限位刚度')",'完全失压结果缺少分位置限位参数')
        self.click('#settled-cases .settled-heading [data-export=settled_csv]')
        with self.saved('失压静载明细.csv').open(encoding='utf-8-sig',newline='') as handle:
            contact = next(row for row in csv.DictReader(handle)
                           if row['失压回路']=='D' and row['支承位置']=='限位 4 轴 / 4 列')
        require(float(contact['采用限位刚度 / kN/mm'])==16. and float(contact['采用限位允许载荷 / kN'])==140.
                and contact['支承状态']=='超载','完全失压明细缺少实际采用的刚度、限值或判定')
        print('通过 · 分位置限位刚度逐页校验、完全失压静载和 CSV',flush=True)

        self.load_lesson('平板挂车 · 两点在前')
        self.click('[data-page="5"]')
        self.wait_js("!!document.querySelector('#field-acc_on')", '轮胎参数页未出现')
        require(js("!document.querySelector('#field-p0_MPa')"),'关闭储能器仍显示初压')
        self.fill('#field-acc_on','true')
        self.wait_js("!!document.querySelector('#field-p0_MPa')", '启用储能器后没有显示初压')
        self.fill('#field-acc_on','false')
        self.click('#open-vehicles')
        self.wait_js("document.querySelectorAll('#library-list [data-kind=legacy_reference]').length===7 && "
                     "!document.querySelector('#library-list [data-kind=personal]')",'新车辆库未显示七款内置历史参考车型')
        self.fill('#library-name','12轴试验车型')
        self.click('#library-save')
        self.wait_js("document.querySelector('#library-list').textContent.includes('12轴试验车型')",'未保存本地车型')
        self.click('#library header button')
        self.click('[data-page="2"]')
        self.fill('#field-m2_t','42')
        self.click('#pick-vehicle')
        owned_model = ("[...document.querySelectorAll('#library-list article')].find(row=>"
                       "row.textContent.includes('12轴试验车型'))?.querySelector('[data-use]')")
        self.wait_js(f"Boolean({owned_model})",'车型未持久化')
        js(f"{owned_model}.click(); true")
        self.wait_js("!document.querySelector('#library-confirm').hidden",'未显示套用预览')
        self.click('#library-accept')
        self.wait_js("!document.querySelector('#library').open && Number(document.querySelector('#field-m2_t').value)===40",'套用车型失败')
        self.click('[data-page="3"]')
        self.fill('#field-xg_mm','3500')
        self.wait_js("document.querySelector('#live-check').textContent.includes('支承内部')",'未实时预警支承越界')
        self.fill('#field-xg_mm','1000')
        self.click('[data-page="1"]')
        self.fill('#field-m1_t','100')
        self.click('[data-page="6"]')
        self.fill('#field-wind_level','12级')
        self.click('[data-page="7"]')
        self.fill('#field-tan_alpha_pct','-7')
        self.wait_js("document.querySelector('#live-check').textContent.includes('侧风校核')",'实时预检遗漏侧风')
        self.click('#open-projects')
        self.wait_js("!!document.querySelector('.library-empty')",'工程版本库未打开')
        self.fill('#library-name','侧风复查')
        self.click('#library-save')
        self.wait_js("!!document.querySelector('#library-list [data-use]')",'未保存工程版本')
        self.click('#library header button')
        self.fill('#field-tan_alpha_pct','0')
        self.click('#open-projects')
        self.wait_js("!!document.querySelector('#library-list [data-use]')",'找不到工程版本')
        self.click('#library-list [data-use]')
        self.wait_js("document.querySelector('#project-unsaved').open",'切换版本未保护未保存输入')
        self.click('#project-unsaved button[value=discard]')
        self.wait_js("document.querySelector('#project-file-status').textContent.includes('版本副本')",'副本状态错误')
        self.click('#calculate')
        self.wait_js("document.querySelector('[data-check=wind] .fail') && document.querySelector('#status').textContent.includes('不合格')",'综合判定遗漏侧风')
        self.wait_js("document.querySelector('.assessment-followup').textContent.includes('复核侧风合力') && !/教材|原程序/.test(document.querySelector('#result').textContent)", '桌面未显示针对侧风的整改建议或用语未统一')
        require(js("!document.querySelector('#result').textContent.includes('按常规运输组织即可')"),'仍有不适用建议')
        print('通过 · 车型保存及套用、版本恢复、动态字段、实时支承预警与侧风汇总',flush=True)

        self.click('.measure summary')
        self.click('[data-measure=template]')
        template = self.saved('-实测模板.csv').read_text(encoding='utf-8-sig').splitlines()
        require('车货总质量' in template[1], '实测模板缺少总质量')
        trial = template[0]+'\n'+template[1][:-1]+'139,验收模拟记录'
        js("const item=new DataTransfer();item.items.add(new File(["+json.dumps(trial)+"],'trial.csv'));"
           "const target=document.querySelector('#measured-file');target.files=item.files;"
           "target.dispatchEvent(new Event('change',{bubbles:true}));true")
        self.wait_js("document.querySelector('#measure-table').textContent.includes('验收模拟记录')",'实测对照未显示')
        self.click('[data-measure=save]')
        result = json.loads(self.saved('-实测对照.json').read_text(encoding='utf-8-sig'))
        require(result['checks'][0]['delta']==1,'实测差值有误')
        print('通过 · 实测模板下载、导入与偏差导出（模拟记录）',flush=True)
        self.check_vehicle_draft_flow()

    def check_vehicle_draft_flow(self):
        from contextlib import closing
        from tools.verify_delivery import require

        js = self.window.evaluate_js
        def new_draft():
            self.click('#new-model')
            self.wait_js("document.querySelector('#project-unsaved').open || "
                         "document.querySelector('#field-case_name')?.value===''", '新建草稿未打开')
            if js("document.querySelector('#project-unsaved').open"):
                self.click('#project-unsaved button[value=discard]')
            self.wait_js("document.querySelector('#field-case_name')?.value===''", '草稿未清空')

        self.load_lesson('平板挂车 · 两点在前')
        self.click('[data-page="3"]')
        self.wait_js("Boolean(document.querySelector('#field-n1') && document.querySelector('#field-n2') && "
                     "document.querySelector('#field-yg_mm'))", '标准三点输入尚未显示')
        require(js("document.querySelector('#field-n2')?.readOnly && document.querySelector('#field-yg_mm')?.readOnly"),
                '标准三点的两点组轴数和横向偏移不是只读')
        self.wait_js("Boolean(document.querySelector('#field-n1'))", '一点组轴数输入未显示')
        self.fill('#field-n1','4')
        self.wait_js("Number(document.querySelector('#field-n2').value)===8",'两点组轴数未实时更新')
        self.fill('#field-manual','true')
        for key,value in {'xA':'-500','yA':'0','xB':'500','yB':'0','xC':'500','yC':'0'}.items():
            self.fill('#field-mp_'+key,value)
        self.check_issue('mp_xA','手工编点')
        self.fill('#field-manual','false')

        self.click('[data-page="5"]')
        self.fill('#field-acc_on','true')
        self.fill('#field-tyre_curve','0:0,20:27')
        self.fill('#field-hydraulic_pressure_curve','0:0,50:10')
        self.fill('#field-accumulator_pv_curve','3:1,10:0.3')
        self.click('#open-vehicles')
        self.wait_js("document.querySelector('#library-name')!==null && !document.querySelector('#library').hasAttribute('aria-busy')",
                     '等待车辆库启动')
        self.fill('#library-name','QA实车三曲线')
        self.click('#library-save')
        self.wait_js("document.querySelector('#library-list').textContent.includes('QA实车三曲线')",'实车标定未保存')
        self.click('#library header button')

        # Seed only this acceptance window's isolated database with the old row shape.
        library = self.api._library
        legacy = {'vehicle_name':'QA旧型','column_count':'2纵列','a_m':'1.6','d_m':'1.2',
                  'b_m':'1.7','H0_m':'0.5','case_vehicle_source':'原数据库 DajianData.Guache'}
        with closing(library._connect()) as con, con:
            con.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)",
                ('qa-old','vehicle','QA旧型｜旧库参考','旧库参考','2026-12-18T01:00:00Z',0,
                 'DajianData.Guache',json.dumps(legacy,ensure_ascii=False)))

        new_draft()
        self.fill('#field-case_name','QA接受车型的另一工程')
        self.click('[data-page="1"]')
        self.fill('#field-m1_t','85')
        self.click('[data-page="3"]')
        self.fill('#field-xg_mm','120')
        self.click('[data-page="7"]')
        self.fill('#field-tan_alpha_pct','2')
        self.click('[data-page="0"]')
        self.click('[data-vehicle-reference="early"] [data-open-vehicles]')
        self.wait_js("document.querySelector('#library-list').textContent.includes('QA实车三曲线')",'首次填写页未打开车辆选择')
        self.fill('#library-query','QA实车三曲线')
        self.click('#library-list [data-use]')
        self.wait_js("!document.querySelector('#library-confirm').hidden",'缺少实车差异预览')
        self.click('#library-accept')
        self.wait_js("document.querySelector('[data-vehicle-reference]').textContent.includes('我的实车配置')",
                     '实车来源未展示')
        self.click('[data-page="5"]')
        require(js("document.querySelector('#field-tyre_curve').value==='0:0,20:27' && "
                   "document.querySelector('#field-hydraulic_pressure_curve').value==='0:0,50:10' && "
                   "document.querySelector('#field-accumulator_pv_curve').value==='3:1,10:0.3'"),'三条实车曲线未完整套用')
        self.click('[data-page="1"]')
        require(js("Number(document.querySelector('#field-m1_t').value)===85"),'套用实车覆盖货物质量')
        self.click('[data-page="3"]')
        require(js("Number(document.querySelector('#field-xg_mm').value)===120"),'套用实车覆盖货物重心')
        self.click('[data-page="7"]')
        require(js("Number(document.querySelector('#field-tan_alpha_pct').value)===2"),'套用实车覆盖路线坡度')

        self.click('[data-page="0"]')
        self.click('[data-vehicle-reference="early"] [data-open-vehicles]')
        self.wait_js("document.querySelector('#library-list').textContent.includes('QA旧型')",'旧库车型未识别')
        self.click('[data-vehicle-filter="legacy_reference"]')
        self.wait_js("document.querySelector('#library-list').textContent.includes('旧库车型参考') && "
                     "!document.querySelector('#library-list').textContent.includes('QA实车三曲线')",'车型分类未区分')
        self.click('#library-list [data-use="qa-old"]')
        self.wait_js("document.querySelector('#library-detail').textContent.includes('套用后仍缺') && "
                     "document.querySelector('#library-detail').textContent.includes('→ 未填')",'旧车型缺项未在切换前预警')
        self.click('#library-cancel')
        self.click('#library header button')
        self.click('[data-page="2"]')
        require(js("Number(document.querySelector('#field-m2_t').value)===40"),'取消车型切换仍改变了质量')
        self.click('#pick-vehicle')
        self.wait_js("document.querySelector('#library-list').textContent.includes('QA旧型')",'车型库重开失败')
        self.click('[data-vehicle-filter="legacy_reference"]')
        self.click('#library-list [data-use="qa-old"]')
        self.wait_js("!document.querySelector('#library-confirm').hidden",'旧参考差异预览未展开')
        self.click('#library-accept')
        self.wait_js("document.querySelector('#field-n').value==='' && document.querySelector('#field-m2_t').value===''",
                     '旧库车型继承了之前车辆的轴数/整车质量')
        self.check_issue('m2_t','请填写',jump=False)
        self.click('[data-page="7"]')
        require(js("Number(document.querySelector('#field-tan_alpha_pct').value)===2"),'旧库车型覆盖了路线')
        offset=len(self.files)
        self.click('#save-as')
        self.wait_for(lambda:len(self.files)>offset and self.files[offset].is_file(),'缺项工程未能保存为草稿')
        saved=json.loads(self.files[offset].read_text(encoding='utf-8-sig'))
        require('n' not in saved and 'm2_t' not in saved and saved.get('vehicle_reference_kind')=='legacy_reference',
                '草稿为旧车型虚填了轴数/质量')
        require(float(saved['m1_t'])==85 and float(saved['xg_mm'])==120 and float(saved['tan_alpha_pct'])==2,
                '草稿里的货物／重心／道路发生变化')
        require(any(row['title']=='QA实车三曲线' and row['vehicle_source']=='personal'
                    for row in library.list()['records']), '应用旧参考后改坏了已经保存的实车配置')
        print('通过 · 自由切页、集中校验、手工编点预检、两点组自动计算、车型分类与三曲线复用、旧参考保留缺项、保存草稿',flush=True)

    def run(self):
        try:
            self.check()
            self.passed = True
        except Exception:
            print_exc()
        finally:
            # The harness only owns its isolated acceptance window.
            with self.api._close_state:
                self.api._close_allowed = True
            self.window.destroy()


def main():
    if sys.platform!='win32':
        print('桌面验收需要 Windows 和 WebView2。')
        return 1
    sys.path.insert(0,str(ROOT))
    import desktop
    import webview
    from app.desktop_projects import DesktopProjects
    from tools.verify_delivery import require

    with TemporaryDirectory(prefix='稳行桌面验收-',ignore_cleanup_errors=True) as directory:
        acceptance = DesktopAcceptance(Path(directory))
        create, start = webview.create_window, webview.start

        def acceptance_window(title, url, **kwargs):
            require(url.startswith('http://127.0.0.1:') and kwargs.get('maximized') is True,
                    '桌面入口未请求本机独立窗口及默认最大化')
            acceptance.api = kwargs['js_api']
            options = dict(kwargs,hidden=True,maximized=False,width=960,height=720)
            window = create(title,url,**options)
            acceptance.window = window
            window.create_file_dialog = acceptance.choose_file
            window.create_confirmation_dialog = acceptance.confirm_overwrite
            return window

        def projects(origin, open_dialog, save_dialog):
            return DesktopProjects(origin,open_dialog,save_dialog,acceptance.folder/'recovery')

        def acceptance_start(**kwargs):
            return start(acceptance.run,**kwargs,private_mode=False,storage_path=str(acceptance.folder/'profile'))

        with (patch.object(webview,'create_window',acceptance_window),
              patch.object(webview,'start',acceptance_start),
              patch.object(desktop,'DesktopProjects',projects)):
            status = desktop.main()
        return int(status!=0 or not acceptance.passed)


if __name__=='__main__':
    sys.exit(main())
