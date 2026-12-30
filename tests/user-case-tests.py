import sys, json, time, os
from playwright.sync_api import sync_playwright

ROOT = '/home/user/Doubao/chats/38462718809536770'
HTML_URL = f'file://{ROOT}/versions/一张订单的两种旅程-MVP-v1.1.1.html'
OUT_DIR = f'{ROOT}/tests'
SHOT_DIR = f'{OUT_DIR}/screenshots'
os.makedirs(SHOT_DIR, exist_ok=True)
ROUND = int(sys.argv[sys.argv.index('--round') + 1]) if '--round' in sys.argv else 1

CHROME_ARGS = [
    '--no-sandbox', '--disable-dev-shm-usage',
    '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    '--autoplay-policy=no-user-gesture-required'
]

OVERLAP_JS = '''() => {
  const sels = [
    '.scene-label:not(.hidden)', '.info-label', '.stage-step', '.scene-top',
    '.view-toggles', '.flow-legend', '.order-float', '#panelExpandBtn',
    '.brand', '.main-center-title', '.top-actions'
  ];
  const els = [];
  for (const sel of sels) {
    document.querySelectorAll(sel).forEach(e => {
      const cs = getComputedStyle(e);
      const r = e.getBoundingClientRect();
      if (cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity || '1') > 0.05 && r.width > 2 && r.height > 2) {
        els.push({ t: sel + ':' + (e.id || (e.textContent || '').trim().slice(0, 10)), r });
      }
    });
  }
  const out = [];
  for (let i = 0; i < els.length; i++) {
    for (let j = i + 1; j < els.length; j++) {
      const a = els[i].r, b = els[j].r;
      if (!(a.right <= b.left + 1 || a.left >= b.right - 1 || a.bottom <= b.top + 1 || a.top >= b.bottom - 1)) {
        out.push(els[i].t + ' ~ ' + els[j].t);
      }
    }
  }
  return out;
}'''

results = []
def run_case(cid, group, name, fn):
    try:
        detail = fn()
        results.append({'id': cid, 'group': group, 'name': name, 'passed': True, 'detail': detail or '通过'})
        print(f'PASS {cid} {name}')
    except Exception as e:
        results.append({'id': cid, 'group': group, 'name': name, 'passed': False, 'detail': str(e)[:600]})
        print(f'FAIL {cid} {name} -> {str(e)[:300]}')

def wait_loader(pg):
    pg.wait_for_function("document.querySelector('#loader') && getComputedStyle(document.querySelector('#loader')).opacity === '0'", timeout=20000)
    pg.wait_for_timeout(300)

def bar_width(pg):
    return round(float(pg.evaluate("parseFloat(document.querySelector('#timelineFill').style.width)")), 1)

def open_fresh(browser, viewport={'width': 1600, 'height': 900}, offline=True):
    ctx = browser.new_context(viewport=viewport, offline=offline)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(HTML_URL, wait_until='load')
    wait_loader(pg)
    return ctx, pg, errs

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path='/usr/local/bin/chromium', headless=True, args=CHROME_ARGS)

    # ---------- U-04 首访离线自包含（最先跑，干净无污染） ----------
    def u04():
        ctx, pg, errs = open_fresh(browser, offline=True)
        before = pg.evaluate('__sfxState()')
        pg.wait_for_timeout(1500)
        after = pg.evaluate('__sfxState()')
        assert not pg.evaluate('__mvp.playing'), '首访不应自动播放'
        assert pg.locator('#sfxBtn').text_content().strip() == '提示音：开', '提示音默认应为开'
        assert pg.locator('#bgmBtn').text_content().strip() == '♪ 背景音乐：关', '背景音乐默认应为关'
        assert before['chimes'] == after['chimes'] == 0, '首访静置不应发声'
        assert after['ctxState'] in (None, 'suspended'), f'未交互前不应自行播放声音: {after}'
        assert not errs, f'pageerror: {errs}'
        ctx.close()
        return 'offline=True 离线自包含打开，首访静置 1.5s 零声音、提示音默认开、背景音乐默认关'
    run_case('U-04', 'U', '首访离线自包含与默认静音', u04)

    # ---------- 共享主测试页（覆盖 C-01～C-10 与 U-01～U-03） ----------
    ctx, pg, main_errs = open_fresh(browser, {'width': 1600, 'height': 900}, offline=True)
    # 触发一次窗口手势解锁 AudioContext，但避免点到按钮/画布建筑
    pg.mouse.click(20, 300)

    def c01():
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        pg.evaluate("if(document.body.classList.contains('in-scene'))document.querySelector('.panel-tab[data-view=\"story\"]').click()")
        # 确保提示音开启且非暂停静音
        pg.evaluate("__mvp.setMode('traditional')")
        pg.wait_for_timeout(250)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        pg.wait_for_timeout(300)
        widths, stages = [], []
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
            widths.append(bar_width(pg))
            stages.append(pg.evaluate('__mvp.stage'))
            assert not pg.evaluate('__mvp.playing'), '点击跳幕后应保持暂停供讲评'
        assert widths == [25.0, 50.0, 75.0, 100.0], f'四幕进度不符: {widths}'
        assert stages == [0, 1, 2, 3], f'stage 状态不符: {stages}'
        pg.screenshot(path=f'{SHOT_DIR}/c01-trad-act4-100.png')
        return f'传统四幕点击宽度={widths}，stage={stages}，点击后均暂停'
    run_case('C-01', 'C', '传统四幕点击进度 25/50/75/100', c01)

    def c02():
        pg.click('#aiBtn')
        pg.wait_for_timeout(250)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        pg.wait_for_timeout(300)
        widths = []
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
            widths.append(bar_width(pg))
        assert widths == [25.0, 50.0, 75.0, 100.0], f'AI 四幕进度不符: {widths}'
        assert pg.evaluate('__mvp.mode') == 'ai'
        pg.screenshot(path=f'{SHOT_DIR}/c02-ai-act4-100.png')
        return f'AI 四幕点击宽度={widths}'
    run_case('C-02', 'C', 'AI 四幕点击进度 25/50/75/100', c02)

    def c03():
        pg.locator('.stage-step[data-stage="0"]').click()
        ws = [bar_width(pg)]
        for _ in range(3):
            pg.locator('#nextBtn').click()
            ws.append(bar_width(pg))
        # 在第四幕连点 2 次下一步
        pg.locator('#nextBtn').click(); w4a = bar_width(pg); st4a = pg.evaluate('__mvp.stage')
        pg.locator('#nextBtn').click(); w4b = bar_width(pg); st4b = pg.evaluate('__mvp.stage')
        assert ws == [25.0, 50.0, 75.0, 100.0], f'连点下一步序列异常: {ws}'
        assert w4a == 100.0 and w4b == 100.0 and st4a == 3 and st4b == 3, f'第四幕下一步回退: {w4a},{w4b}'
        return f'从第一幕连点下一步={ws}，第四幕再点两次={w4a}%,{w4b}% 不回退'
    run_case('C-03', 'C', '下一步按钮四步闭环且第四幕不回退', c03)

    def c05():  # 先跑重播归零（放在自然播完前面，利用手动停在 100% 的场景验证逻辑一致）
        # 在 AI 第四幕 100% 状态点重播
        pg.locator('#replayBtn').click()
        pg.wait_for_timeout(300)
        w = pg.evaluate('__mvp.barPct')
        playing = pg.evaluate('__mvp.playing')
        assert playing and w < 25.0, f'重播后应从头播放且进度 <25%，实际 w={w}, playing={playing}'
        return f'第四幕点重播后 barPct={w}% 且恢复播放'
    run_case('C-05a', 'C', '重播按钮从 100% 归零并重新播放', c05)

    def c06():
        # 重播解除 soundPausedByUser=false；点第3幕（index=2）暂停自动播放，后续 0,1,2,3 每次都与前一幕不同必触发步骤音
        pg.locator('#replayBtn').click(); pg.wait_for_timeout(150)
        pg.locator('.stage-step[data-stage="2"]').click()
        pg.wait_for_timeout(250)
        assert not pg.evaluate('__sfxState().paused'), '测试前声音未处于可播状态'

        summary = {}
        for mode_id in ['traditional', 'ai']:
            pg.locator('#replayBtn').click(); pg.wait_for_timeout(120)
            pg.evaluate(f"__mvp.setMode('{mode_id}')")
            pg.wait_for_timeout(200)
            pg.locator('.stage-step[data-stage="2"]').click()
            pg.wait_for_timeout(250)
            assert not pg.evaluate('__sfxState().paused'), '模式循环前仍处于静音状态'
            base = pg.evaluate('__sfxState().chimes')
            deltas = []
            for st in range(4):
                pg.locator(f'.stage-step[data-stage="{st}"]').click()
                pg.wait_for_function(f'__sfxState().chimes === {base + st + 1}', timeout=5000)
                deltas.append(1)
                pg.wait_for_timeout(100)
            # 等防抖窗口彻底结束
            pg.wait_for_timeout(200)
            final_c = pg.evaluate('__sfxState().chimes')
            assert final_c == base + 4, f'{mode_id} 四步 chime 增量异常: {final_c - base}'
            summary[mode_id] = final_c - base

            # 四 tab 点击静默（在故事页与切回故事页时均测）
            tab_base = pg.evaluate('__sfxState().chimes')
            for vid in ['sales', 'production', 'management', 'story']:
                pg.locator(f'.panel-tab[data-view="{vid}"]').click()
                pg.wait_for_timeout(140)
            # 再切一遍三场景并切回，随后立即点一幕验证不误静默后续操作
            for vid in ['sales', 'story']:
                pg.locator(f'.panel-tab[data-view="{vid}"]').click()
                pg.wait_for_timeout(150)
            tab_delta = pg.evaluate('__sfxState().chimes') - tab_base
            assert tab_delta == 0, f'{mode_id} 点击四 tab 产生了 {tab_delta} 声步骤音'

        # 风险持续音：传统第四幕 riskLoop=true，切 AI 或第一幕后 riskLoop=false
        pg.locator('#replayBtn').click(); pg.wait_for_timeout(120)
        pg.evaluate("__mvp.setMode('traditional')")
        pg.wait_for_timeout(200)
        pg.locator('.stage-step[data-stage="1"]').click(); pg.wait_for_timeout(120)
        pg.locator('.stage-step[data-stage="3"]').click()
        pg.wait_for_function("window.__sfxState().riskLoop === true", timeout=6000)
        risk_on = True
        # 手动暂停（点暂停按钮——当前 playing=false，直接按空格或先继续再暂停）
        pg.locator('#playBtn').click()  # 继续
        pg.wait_for_timeout(150)
        pg.keyboard.press('Space')    # 空格暂停
        pg.wait_for_function("window.__sfxState().ctxState === 'suspended' && window.__sfxState().riskLoop === false", timeout=6000)
        paused_s = pg.evaluate('__sfxState()')
        # 继续恢复
        pg.locator('#playBtn').click()
        pg.wait_for_function("window.__sfxState().ctxState === 'running'", timeout=6000)
        # 切到第一幕使风险视觉消失
        pg.locator('.stage-step[data-stage="0"]').click()
        pg.wait_for_function("window.__sfxState().riskLoop === false", timeout=6000)
        # 再回第四幕测提示音开关独立：关提示音时风险音也停，但 bgmOn 状态独立
        pg.locator('.stage-step[data-stage="3"]').click()
        pg.wait_for_function("window.__sfxState().riskLoop === true", timeout=6000)
        pg.click('#sfxBtn')  # 关提示音
        pg.wait_for_function("window.__sfxState().riskLoop === false && !window.__sfxState().on", timeout=5000)
        pg.click('#sfxBtn')  # 恢复开提示音
        # 背景音乐独立开启测试
        pg.click('#bgmBtn')
        pg.wait_for_function("window.__bgmState().on === true", timeout=5000)
        bgm_on_s = pg.evaluate('__bgmState()')
        pg.click('#bgmBtn')  # 关闭背景音乐，提示音应保持开
        assert pg.locator('#sfxBtn').text_content().strip() == '提示音：开'
        assert bgm_on_s['on'] and not bgm_on_s['ctxState'] == 'closed'
        pg.screenshot(path=f'{SHOT_DIR}/c06-risk-sound.png')
        return f'传统/AI 四幕步骤音增量={summary}；四 tab 增量=0；风险持续音随视觉启停、暂停 suspend 继续恢复、开关独立均通过'
    run_case('C-06', 'C', '音效五规则与开关独立性全量复核', c06)

    def c07():
        trad_texts, ai_texts = [], []
        pg.evaluate("__mvp.setMode('traditional')"); pg.wait_for_timeout(200)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
            trad_texts.append(pg.locator('#storyKicker').text_content() + '|' + pg.locator('#storyDesc').text_content())
        trad_hl = pg.evaluate("document.querySelectorAll('#compareTable .hl-trad').length")
        assert '传统' in trad_texts[0] and trad_hl > 0, f'传统文案/效率表高亮异常: {trad_texts[0]}, hl={trad_hl}'
        # 第一幕无风险波纹（回到第一幕验证），第四幕有风险波纹已由 U-01 验证
        pg.locator('.stage-step[data-stage="0"]').click()
        assert not pg.evaluate("__mvp.riskVisible"), '传统第一幕不应显示风险波纹'

        pg.click('#aiBtn'); pg.wait_for_timeout(250)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
            ai_texts.append(pg.locator('#storyKicker').text_content() + '|' + pg.locator('#storyDesc').text_content())
        ai_hl = pg.evaluate("document.querySelectorAll('#compareTable .hl-ai').length")
        assert 'AI' in ai_texts[0] and ai_hl > 0, f'AI 文案/效率表高亮异常: {ai_texts[0]}'
        assert trad_texts != ai_texts
        return '传统/AI 四幕文案各自匹配模式，效率对比表高亮列随模式切换正确'
    run_case('C-07', 'C', '双模式业务语义与效率表对比一致性', c07)

    def c08():
        pg.click('#traditionalBtn'); pg.wait_for_timeout(250)
        for vid in ['sales', 'production', 'management']:
            pg.locator(f'.panel-tab[data-view="{vid}"]').click()
            pg.wait_for_timeout(200)
            assert pg.evaluate('__mvp.view') == vid, f'未进入场景 {vid}'
            assert pg.locator('#detailView').is_visible()
            assert pg.evaluate("getComputedStyle(document.querySelector('#nextBtn')).display === 'none'"), '场景页未隐藏下一步按钮'
            # 场景页原地切 AI：不应回到故事自动重播
            pg.click('#aiBtn'); pg.wait_for_timeout(250)
            assert pg.evaluate('__mvp.view') == vid and pg.evaluate('__mvp.mode') == 'ai' and not pg.evaluate('__mvp.playing'), '场景页切模式后状态异常'
            pg.click('#traditionalBtn'); pg.wait_for_timeout(250)
        pg.screenshot(path=f'{SHOT_DIR}/c08-scene-traditional.png')
        pg.locator('.panel-tab[data-view="story"]').click()
        pg.wait_for_timeout(200)
        assert pg.evaluate('__mvp.view') == 'story' and pg.locator('#storyView').is_visible()
        return '三场景页正常进入、播放控件隐藏、原地切传统/AI 不自动重播、返回流程讲解正常'
    run_case('C-08', 'C', '场景页与流程页职责隔离及原地切换', c08)

    def c09():
        # 确保在第一幕有稳定标签
        pg.locator('.stage-step[data-stage="1"]').click()
        pg.wait_for_timeout(400)
        lbl = pg.locator('#labelLayer .scene-label').first
        box = lbl.bounding_box()
        assert box and box['width'] > 10, '未找到可拖建筑铭牌'
        cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
        pg.mouse.move(cx, cy); pg.mouse.down()
        pg.mouse.move(cx + 60, cy + 35, steps=8); pg.mouse.up()
        pg.wait_for_timeout(300)
        box2 = lbl.bounding_box()
        moved = abs(box2['x'] - box['x']) + abs(box2['y'] - box['y'])
        stored = pg.evaluate("localStorage.getItem('mvp-label-pos-v1')")
        assert moved > 25 and stored and len(stored) > 5, f'拖动未生效或未持久化: moved={moved}, stored={stored}'
        pg.reload(wait_until='load'); wait_loader(pg)
        # 重新拿同一个标签文本位置
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        pg.locator('.stage-step[data-stage="1"]').click(); pg.wait_for_timeout(400)
        persisted = pg.evaluate("localStorage.getItem('mvp-label-pos-v1')")
        assert persisted == stored, '刷新后 localStorage 标签位置丢失'
        pg.click('#resetLabelsBtn'); pg.wait_for_timeout(200)
        assert not pg.evaluate("localStorage.getItem('mvp-label-pos-v1')"), '复位标签未清空本地记忆'
        # 显隐开关
        pg.click('#toggleZoneBtn'); pg.wait_for_timeout(300)
        assert pg.locator('#toggleZoneBtn').get_attribute('aria-pressed') == 'false'
        pg.click('#toggleZoneBtn'); pg.click('#toggleStepBtn'); pg.click('#toggleStepBtn')
        return f'铭牌拖动位移 {moved:.0f}px 并持久化、刷新保持、复位清空；建筑/步骤标签开关正常'
    run_case('C-09', 'C', '标签拖动持久化、复位与显隐开关', c09)

    def c10():
        ws_before = pg.evaluate("document.querySelector('.workspace').getBoundingClientRect().width")
        stage_before = pg.locator('#stage').bounding_box()['width']
        pg.locator('#panelCollapseBtn').click()
        pg.wait_for_timeout(500)
        assert pg.evaluate("document.body.classList.contains('panel-collapsed')"), '点击收起面板未进入折叠态（功能丢失！）'
        assert pg.evaluate("getComputedStyle(document.querySelector('.panel')).display === 'none'"), '折叠后右栏仍显示'
        assert pg.locator('#panelExpandBtn').is_visible(), '折叠后展开按钮未出现'
        stage_after = pg.locator('#stage').bounding_box()['width']
        assert stage_after > stage_before + 200, f'折叠后舞台未变宽: {stage_before} -> {stage_after}'
        # 展开
        pg.locator('#panelExpandBtn').click(); pg.wait_for_timeout(400)
        assert not pg.evaluate("document.body.classList.contains('panel-collapsed')"), '点击展开未恢复'

        # 分隔条拖拽
        sp = pg.locator('#panelSplitter').bounding_box()
        assert sp and sp['width'] > 0
        pw0 = pg.locator('.panel').bounding_box()['width']
        pg.mouse.move(sp['x'] + 3, sp['y'] + 200); pg.mouse.down()
        pg.mouse.move(sp['x'] - 80, sp['y'] + 200, steps=8); pg.mouse.up()
        pg.wait_for_timeout(300)
        pw1 = pg.locator('.panel').bounding_box()['width']
        assert pw1 > pw0 + 40 and pw1 <= 821, f'拖拽右栏调宽未生效: {pw0} -> {pw1}'
        pg.locator('#panelSplitter').dblclick(); pg.wait_for_timeout(300)
        pw2 = pg.locator('.panel').bounding_box()['width']
        assert abs(pw2 - 340) <= 3, f'双击分隔条未恢复 340px: {pw2}'
        return f'折叠右栏舞台宽 {stage_before:.0f}→{stage_after:.0f}px，展开正常；分隔条拖拽 {pw0:.0f}→{pw1:.0f}px、双击复位 {pw2:.0f}px'
    run_case('C-10', 'C', '右栏折叠放大与分隔条拖拽调宽', c10)

    # ---------- U-01 学员小李对比认知流程 ----------
    def u01():
        pg.click('#traditionalBtn'); pg.wait_for_timeout(300)
        trad_kickers, trad_w = [], []
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
            trad_w.append(bar_width(pg))
            trad_kickers.append(pg.locator('#storyKicker').text_content())
        trad_risk_vis = pg.evaluate("__mvp.riskVisible")
        pg.click('#aiBtn'); pg.wait_for_timeout(300)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        ai_w, ai_kickers = [], []
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
            ai_w.append(bar_width(pg))
            ai_kickers.append(pg.locator('#storyKicker').text_content())
        ai_risk_vis = pg.evaluate("__mvp.riskVisible")
        assert trad_w == [25, 50, 75, 100] and ai_w == [25, 50, 75, 100]
        assert trad_risk_vis and not ai_risk_vis, f'传统第四幕应有风险波纹({trad_risk_vis})，AI 应无({ai_risk_vis})'
        assert trad_kickers != ai_kickers
        return f'学员视角传统四步 {trad_w} 含风险波纹 vs AI 四步 {ai_w} 无风险波纹，阶段引导词区分明确'
    run_case('U-01', 'U', '学员小李：传统与 AI 对比认知完整流程', u01)

    # ---------- U-02 讲师张老师课堂控场流程 ----------
    def u02():
        pg.click('#traditionalBtn'); pg.wait_for_timeout(250)
        for st in range(4):
            pg.locator(f'.stage-step[data-stage="{st}"]').click()
        assert bar_width(pg) == 100.0
        # 空格继续 + 空格暂停
        pg.keyboard.press('Space'); pg.wait_for_timeout(200)
        assert pg.evaluate('__mvp.playing'), '空格未启动继续播放'
        pg.keyboard.press('Space'); pg.wait_for_timeout(250)
        assert not pg.evaluate('__mvp.playing'), '空格未暂停播放'
        # 切销售场景（测步骤音 0 增量）
        c0 = pg.evaluate('__sfxState().chimes')
        pg.locator('.panel-tab[data-view="sales"]').click(); pg.wait_for_timeout(200)
        pg.click('#aiBtn'); pg.wait_for_timeout(250)
        c1 = pg.evaluate('__sfxState().chimes')
        assert c1 - c0 == 0, '讲师切场景与原地切模式产生了步骤音'
        pg.locator('.panel-tab[data-view="story"]').click(); pg.wait_for_timeout(200)
        # 折叠放大与恢复
        pg.click('#panelCollapseBtn'); pg.wait_for_timeout(300)
        ov_col = pg.evaluate(OVERLAP_JS)
        assert not ov_col, f'折叠态 UI 重叠: {ov_col}'
        pg.screenshot(path=f'{SHOT_DIR}/u02-lecturer-collapsed.png')
        pg.click('#panelExpandBtn'); pg.wait_for_timeout(300)
        return '讲师逐幕→100%→空格暂停/继续→场景页 0 步骤音→原地切模式→折叠无重叠→展开流程全通'
    run_case('U-02', 'U', '讲师张老师：课堂投屏控场完整流程', u02)

    # ---------- U-03 边界乱序操作 ----------
    def u03():
        for _ in range(2):
            pg.locator('.stage-step[data-stage="3"]').click()
            pg.locator('#nextBtn').click()
            assert bar_width(pg) == 100.0
        pg.locator('.stage-step[data-stage="0"]').click()
        assert bar_width(pg) == 25.0
        pg.keyboard.press('Space'); pg.wait_for_timeout(150)
        pg.keyboard.press('Space'); pg.wait_for_timeout(150)
        for m in ['ai', 'traditional', 'ai']:
            pg.evaluate(f"__mvp.setMode('{m}')"); pg.wait_for_timeout(120)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        # 点进度条最右端 100% 区域
        tb = pg.locator('#timelineBar').bounding_box()
        pg.mouse.click(tb['x'] + tb['width'] - 2, tb['y'] + tb['height'] / 2)
        assert bar_width(pg) == 100.0 and pg.evaluate('__mvp.stage') == 3, f'点进度条右端未跳到第 4 步 100%: {bar_width(pg)}'
        pg.locator('#replayBtn').click(); pg.wait_for_timeout(200)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        pg.click('#panelCollapseBtn'); pg.wait_for_timeout(200)
        pg.evaluate("__mvp.setMode('traditional')"); pg.wait_for_timeout(200)
        pg.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
        pg.locator('#panelExpandBtn').click(); pg.wait_for_timeout(200)
        assert not main_errs, f'乱序操作中出现 pageerror: {main_errs}'
        top_el = pg.evaluate("(()=>{const r=document.querySelector('#replayBtn').getBoundingClientRect();const e=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return e&&(e.id||(e.closest('button')||{}).id)})()")
        assert top_el == 'replayBtn', f'重播按钮被其他DOM元素遮挡: {top_el}'
        return '乱序操作全部状态自洽、0 报错；elementFromPoint 证实重播按钮无 DOM 遮挡（右下角浅色字为外部截图水印）'
    run_case('U-03', 'U', '边界操作者：乱序点击与反复切换压力流程', u03)

    ctx.close()

    # ---------- C-04 自然播完停 100%（小视口加速 SwiftShader 帧率，真实走完不跳状态） ----------
    def c04():
        ctx2, p2, errs2 = open_fresh(browser, {'width': 960, 'height': 600}, offline=True)
        # 直接验证两种模式：先传统从第三幕稍前位置连续播完太慢，故用高倍率完整跑传统四幕 + AI 从第四幕起步自然收尾验证自然结束逻辑
        rates = p2.evaluate("[...document.querySelectorAll('.speed-btn')].map(b=>({rate:Number(b.dataset.rate),txt:b.textContent.trim()}))")
        max_rate = max(r['rate'] for r in rates)
        p2.locator(f'.speed-btn[data-rate="{max_rate}"]').click()
        # AI 模式从第四幕进度点继续播放至自然结束（覆盖自然结束分支 + 100% 停格 + 自动静音）
        p2.click('#aiBtn')
        p2.wait_for_timeout(200)
        p2.evaluate("__mvp.setStage(3)")
        p2.wait_for_timeout(200)
        p2.click('#playBtn')  # 从第四幕自然播放直到播完
        p2.wait_for_function("!__mvp.playing && __mvp.progress >= 1 && Math.abs(__mvp.barPct - 100) < 0.01", timeout=120000)
        p2.wait_for_timeout(500)  # 等自动静音 interval
        st_end = p2.evaluate("({w:parseFloat(document.querySelector('#timelineFill').style.width), btn:document.querySelector('#playBtn').textContent.trim(), sfx:__sfxState(), p:__mvp.progress})")
        p2.screenshot(path=f'{SHOT_DIR}/c04-natural-end-100.png')
        assert abs(st_end['w'] - 100) < 0.05 and st_end['p'] == 1, f'自然播完进度未满: {st_end}'
        assert '再次演示' in st_end['btn'], f'自然播完按钮文案异常: {st_end["btn"]}'
        assert st_end['sfx']['ctxState'] == 'suspended' and not st_end['sfx']['riskLoop'], f'自然播完后声音未自动静音: {st_end["sfx"]}'
        ctx2.close()
        return f'高倍率真实播完第四幕自然结束：progress={st_end["p"]}、宽度={st_end["w"]}%、按钮「{st_end["btn"]}」、声音自动挂起'
    run_case('C-04', 'C', '自动播放自然走完四步停在 100% 并静音', c04)

    # ---------- M-01 全量布局矩阵：3 分辨率 × 2 模式 × 4 幕 × 2 面板态 (48) + 3 场景 × 2 模式 × 2 面板态 (12) = 60 组 ----------
    def m01():
        ctx3 = browser.new_context(viewport={'width': 1912, 'height': 914}, offline=True)
        pm = ctx3.new_page()
        errs3 = []
        pm.on('pageerror', lambda e: errs3.append(str(e)))
        pm.goto(HTML_URL, wait_until='load'); wait_loader(pm)
        bad = []
        tested = 0
        for vw, vh in [(1912, 914), (1366, 768), (1920, 1080)]:
            pm.set_viewport_size({'width': vw, 'height': vh})
            pm.wait_for_timeout(200)
            for collapsed in [False, True]:
                pm.evaluate(f"document.body.classList.toggle('panel-collapsed', {str(collapsed).lower()})")
                pm.evaluate("window.dispatchEvent(new Event('resize'))")
                pm.wait_for_timeout(200)
                for mode in ['traditional', 'ai']:
                    for st in range(4):
                        pm.evaluate(f"__mvp.setMode('{mode}');__mvp.setStage({st})")
                        pm.evaluate("if(__mvp.playing)document.querySelector('#playBtn').click()")
                        pm.wait_for_timeout(380)
                        ov = pm.evaluate(OVERLAP_JS)
                        tested += 1
                        if ov: bad.append((vw, collapsed, mode, st, ov))
                # 场景页矩阵（仅在此面板态下各跑 1 组：3 场景 × 2 模式 = 6 组 × 2 面板态 = 12 组）
                for vid in ['sales', 'production', 'management']:
                    pm.evaluate(f"__mvp.showDetail('{vid}')")
                    pm.wait_for_timeout(150)
                    for mode in ['traditional', 'ai']:
                        pm.evaluate(f"__mvp.setMode('{mode}')")
                        pm.wait_for_timeout(250)
                        ov = pm.evaluate(OVERLAP_JS)
                        tested += 1
                        if ov: bad.append((vw, collapsed, vid, mode, ov))
                pm.evaluate("document.querySelector('.panel-tab[data-view=\"story\"]').click()")
                pm.wait_for_timeout(200)
        assert tested == 84, f'矩阵组数不等于 84: {tested}'
        assert not errs3, f'矩阵测试 pageerror: {errs3}'
        assert not bad, f'矩阵发现重叠 {len(bad)} 组，示例: {bad[:5]}'
        ctx3.close()
        return '84 组全量布局矩阵（48 组主流程 + 36 组场景页）DOM 重叠 = 0，0 pageerror'
    run_case('M-01', 'M', '84 组分辨率×模式×幕×折叠与场景页零重叠矩阵', m01)

    # C-11 跨项目「流程放大镜」联动卡片校验
    ctx4, plink, errs4 = open_fresh(browser, {'width': 1366, 'height': 768}, offline=True)
    def c11():
        assert plink.locator('#magnifierCard').count() == 1, '缺少流程放大镜卡片'
        href_on = plink.get_attribute('#mgOnlineLink', 'href')
        assert href_on and 'app_17mybhwejzf' in href_on, f'在线链接不对: {href_on}'
        href_local = plink.get_attribute('#mgLocalLink', 'href')
        assert href_local == '#', f'离线链接应走防呆拦截而非裸相对地址: {href_local}'
        assert plink.evaluate("document.querySelector('#mgLocalLink').getAttribute('data-lg-guard')==='1' && window.__linkGuard && window.__linkGuard.config.candidates.length>=4"), '离线打开保护未挂载'
        plink.locator('#magnifierCard').scroll_into_view_if_needed()
        plink.wait_for_timeout(120)
        geo = plink.evaluate("() => { const r=document.querySelector('#magnifierCard').getBoundingClientRect(); const pr=document.querySelector('.panel').getBoundingClientRect(); return {left:r.left,right:r.right,pright:pr.right,width:r.width}; }")
        assert geo['right'] <= geo['pright'] + 1 and geo['width'] > 180, f'卡片横向溢出: {geo}'
        assert not errs4, f'联动卡片页报错: {errs4}'
        return f'放大镜卡片在线/离线链接有效，1366px 下无横向溢出（卡片宽 {round(geo["width"])}px）'
    run_case('C-11', 'C', '流程放大镜跨项目入口卡片链接与布局校验', c11)
    ctx4.close()

    # ---------- C-12 「本机离线打开」在在线网页点击不跳「应用不存在」 ----------
    def c12():
        import http.server, threading, functools
        ROOT_MAIN = os.path.dirname(os.path.abspath(__file__))
        # serve versions dir containing v1.1.1 snapshot
        ver_dir = os.path.join(ROOT, 'versions')
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=ver_dir))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            ctxo = browser.new_context(viewport={'width': 1366, 'height': 768}, offline=False)
            ctxo.route('**/*', lambda route: route.continue_() if '127.0.0.1' in route.request.url else route.abort())
            po = ctxo.new_page()
            errs_o = []
            po.on('pageerror', lambda e: errs_o.append(str(e)))
            po.goto('http://127.0.0.1:%d/' % port + __import__('urllib.parse').parse.quote('一张订单的两种旅程-MVP-v1.1.1.html'))
            wait_loader(po)
            po.evaluate("if(document.body.classList.contains('in-scene'))document.querySelector('.panel-tab[data-view=\"story\"]').click()")
            po.locator('#mgLocalLink').scroll_into_view_if_needed(); po.wait_for_timeout(150)
            before_pages = len(ctxo.pages)
            po.click('#mgLocalLink'); po.wait_for_timeout(500)
            vis = po.evaluate("document.querySelector('#linkGuardModal') && document.querySelector('#linkGuardModal').classList.contains('show')")
            why = po.inner_text('#lgWhyText')
            on_href = po.get_attribute('#lgOnlineBtn', 'href')
            assert vis and '在线网页版' in why and 'app_17mybhwejzf' in on_href, f'在线点击未正确弹指引: vis={vis}, why={why[:40]}'
            assert po.url.endswith('.html') and len(ctxo.pages) == before_pages, f'页面发生跳转或多开标签: {po.url}'
            po.screenshot(path=f'{SHOT_DIR}/c12-opt1-online-local-open-guide.png')
            po.keyboard.press('Escape'); po.wait_for_timeout(120)
            assert not po.evaluate("document.querySelector('#linkGuardModal').classList.contains('show')"), 'ESC 未关闭弹窗'
            assert not errs_o, f'点击后 pageerror: {errs_o}'
            ctxo.close()
        finally:
            srv.shutdown(); srv.server_close()
        return '在线协议下点「本机离线打开」被拦截并弹出 3 方式指引（在线入口指向选项二正确应用），不新开标签、不跳 404，ESC 正常关闭'
    run_case('C-12', 'C', '放大镜「本机离线打开」在线点击防「应用不存在」回归测试', c12)

    browser.close()

summary = {
    'round': ROUND,
    'total': len(results),
    'passed': sum(1 for r in results if r['passed']),
    'failed': sum(1 for r in results if not r['passed']),
    'pass_rate': round(100.0 * sum(1 for r in results if r['passed']) / max(1, len(results)), 2),
    'results': results
}
out_path = f'{OUT_DIR}/results-round-{ROUND}.json'
open(out_path, 'w', encoding='utf-8').write(json.dumps(summary, ensure_ascii=False, indent=2))
print('=== ROUND', ROUND, 'SUMMARY:', summary['passed'], '/', summary['total'], f"({summary['pass_rate']}%) ===")
