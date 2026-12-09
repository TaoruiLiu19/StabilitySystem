"""用户登录弹窗 - 深海军蓝渐变背景 + 白色横版卡片（苹果极简风重排版）。

重排原则（只动布局与视觉层级，颜色 / 文案 / 元素数量一律不变）：
  1. 表单列宽 400px（输入框 / 按钮同宽），不再拉满卡片，避免控件明显长于其中文字；
  2. 圆角成套：卡片 20px、输入框 12px、按钮 12px（原先 14/8/8 比例偏“网页风”）；
  3. 阴影更大更淡（blur 64、透明度 45、下移 18），不再发灰发硬；
  4. 输入框改为浅灰填充、无可见边框，聚焦时转白 + 主题蓝 1px 描边
     （默认态也保留 1px 边框，聚焦时才不会因边框出现而抖动）；
  5. 去掉“用户名 / 密码”文字标签，含义由占位符承担——Qt 5.15 下占位符
     在输入框获得焦点后依然显示，已实测确认，不会出现“点进去就没了”；
  6. 卡片顶部顺序为：公司名小字（© 昆明中远海运物流有限公司，原在底部页脚，整行上移、
     样式不变）→ 主标题“公路大件运输绑扎验算系统”（自身在卡片内居中）；
     版本号 V1.0 作为**独立**小字挂在标题末尾——降一档字号、转灰、与标题基线对齐；
  7. 纵向节奏按 20 / 52 / 18 / 52 网格排布，主内容块在卡片内垂直居中。
"""
from PyQt5.QtWidgets import (QDialog, QLabel, QLineEdit, QPushButton, QMessageBox,
                             QVBoxLayout, QHBoxLayout, QFrame, QGraphicsDropShadowEffect,
                             QDesktopWidget)
from PyQt5.QtGui import QLinearGradient, QPalette, QBrush, QColor, QFont, QFontMetrics
from PyQt5.QtCore import Qt

from config import LOGIN_USERS, APP_NAME, APP_VERSION
from .qtutil import _app_font, APP_QSS

# ================= 尺寸 =================
DIALOG_W, DIALOG_H = 1060, 740        # 渐变底 + 居中卡片
CARD_W, CARD_H = 700, 560             # 横版卡片（主标题单行）
FIELD_W, FIELD_H = 400, 52            # 表单列宽：输入框与按钮同宽（不再拉满）
CARD_RADIUS = 20
FIELD_RADIUS = 12
VER_RATIO = 0.6                       # 版本号“小尾巴”字号 = 主标题 × 0.6
VER_FLOOR = 9                         # 小尾巴最小字号
VER_GAP = 8                           # 主标题与小尾巴之间的间距(px)
# ========================================

# 原深海军蓝渐变背景 + 主界面同款配色（颜色值一律保持不变）
COLOR_BG_START = "#0F2C59"
COLOR_BG_END = "#2B6CB0"
COLOR_CARD = "#FFFFFF"
COLOR_TITLE = "#1A365D"
COLOR_COMPANY = "#718096"    # 次级灰：版本号 V1.0 小尾巴
COLOR_LABEL = "#4A5568"      # 备用：若日后恢复文字标签沿用此灰
COLOR_BORDER = "#CBD5E0"     # 备用：若日后恢复描边式输入框沿用此灰
COLOR_FOCUS = "#3182CE"
COLOR_BLUE = "#2B6CB0"
COLOR_BLUE_HOVER = "#3182CE"
COLOR_BLUE_PRESSED = "#2C5282"
COLOR_FOOT = "#A0AEC0"       # 公司名小字（已从卡片底部页脚移到系统名称上方）
# 苹果式填充输入框：以下三色为中性明暗层级，不属于主题色
COLOR_FIELD_BG = "#F5F5F7"
COLOR_FIELD_HOVER = "#EFF1F4"
COLOR_PLACEHOLDER = "#A0AEC0"


class LoginDialog(QDialog):
    """用户登录对话框 - 深海军蓝渐变背景 + 白色横版卡片。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}{APP_VERSION} - 用户登录")
        self.setFixedSize(DIALOG_W, DIALOG_H)

        # 强制窗口在屏幕正中间打开，防止跑到屏幕外
        self._center_window()

        self.setStyleSheet(APP_QSS)
        self.setFont(_app_font(10))

        self._apply_gradient()
        self._build_ui()

        # 回车即可登录
        self.edt_user.setFocus()
        self.edt_user.returnPressed.connect(self.edt_pwd.setFocus)  # 用户名回车跳到密码
        self.edt_pwd.returnPressed.connect(self.check_login)        # 密码回车直接登录

    def _center_window(self):
        """让窗口在屏幕正中间打开"""
        screen = QDesktopWidget().screenGeometry()
        x = (screen.width() - DIALOG_W) // 2
        y = (screen.height() - DIALOG_H) // 2
        self.move(x, y)

    def _fit_title_pt(self, prefer=18, floor=13):
        """按当前屏幕 DPI 实测“主标题 + 版本小尾巴”总宽，选出横版卡片内单行放得下的最大字号。

        卡片宽度是像素、字号是 pt，两者随 DPI 的比例并不同步：缩放到 200% 以上时
        同样的 18pt 会明显变宽。这里用渲染同一套 QFontMetrics 实测，逐档退让，
        保证任何缩放下主标题（含小尾巴）都是单行且不被横向裁切。
        """
        limit = CARD_W - 48
        for pt in range(prefer, floor - 1, -1):
            if self._title_width(pt) <= limit:
                return pt
        return floor

    @staticmethod
    def _ver_pt(title_pt):
        """版本号小尾巴字号：始终比主标题小一档（约 0.6 倍），便于贴成“尾巴”。"""
        return max(VER_FLOOR, round(title_pt * VER_RATIO))

    @classmethod
    def _title_width(cls, pt):
        """主标题 + 版本号的总宽，与渲染使用同一套字体度量。"""
        fm_t = QFontMetrics(QFont("Microsoft YaHei", pt, QFont.Bold))
        fm_v = QFontMetrics(QFont("Microsoft YaHei", cls._ver_pt(pt)))
        return (fm_t.horizontalAdvance(APP_NAME) + VER_GAP
                + fm_v.horizontalAdvance(APP_VERSION))

    def _build_title_row(self):
        """构建“主标题居中 + 版本号小尾巴”的一行。

        主标题单独占一个 QLabel 并按自身宽度在卡片内居中；版本号是**独立**的小字
        QLabel，挂在标题末尾（不是混进标题文字里），靠固定左缩进 + 底对齐实现。
        """
        title_pt = self._fit_title_pt()
        ver_pt = self._ver_pt(title_pt)

        title = QLabel(APP_NAME)
        title.setFont(QFont("Microsoft YaHei", title_pt, QFont.Bold))
        title.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        title.setStyleSheet(
            "border: none;"
            f" color: {COLOR_TITLE};"
            f" font-family: 'Microsoft YaHei'; font-size: {title_pt}pt;"
            " font-weight: bold;")

        ver = QLabel(APP_VERSION)
        ver.setFont(QFont("Microsoft YaHei", ver_pt))
        ver.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        ver.setStyleSheet(
            "border: none;"
            f" color: {COLOR_COMPANY};"
            f" font-family: 'Microsoft YaHei'; font-size: {ver_pt}pt;"
            " font-weight: normal;")
        # 与主标题基线对齐：底对齐后，再按两者下沿（descent）之差把版本号抬回基线
        lift = max(0, QFontMetrics(title.font()).descent()
                      - QFontMetrics(ver.font()).descent())
        ver.setContentsMargins(0, 0, 0, lift)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        # 固定左缩进 = (卡片宽 - 标题宽)/2 → 主标题自身在卡片内居中，
        # 右侧余量全部留白，版本号紧跟在标题末尾
        row.addSpacing(max(0, (CARD_W - title.sizeHint().width()) // 2))
        row.addWidget(title)
        row.addSpacing(VER_GAP)
        row.addWidget(ver, alignment=Qt.AlignBottom)
        row.addStretch(1)
        return row

    def _apply_gradient(self):
        """深海军蓝 → 中蓝渐变：两个端色完全不变，仅用 smoothstep 缓动
        把明暗过渡拉平缓（多停靠点插值，避免中段跳变、两端过硬）。"""
        c0, c1 = QColor(COLOR_BG_START), QColor(COLOR_BG_END)
        gradient = QLinearGradient(0, 0, DIALOG_W, DIALOG_H)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            s = t * t * (3.0 - 2.0 * t)
            gradient.setColorAt(t, QColor(
                round(c0.red() + (c1.red() - c0.red()) * s),
                round(c0.green() + (c1.green() - c0.green()) * s),
                round(c0.blue() + (c1.blue() - c0.blue()) * s)))

        pal = self.palette()
        pal.setBrush(QPalette.Window, QBrush(gradient))
        self.setPalette(pal)
        self.setAutoFillBackground(True)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        # ---- 白色卡片（纯白无边框，柔和阴影）----
        card = QFrame()
        card.setObjectName("loginCard")
        card.setFixedSize(CARD_W, CARD_H)
        # 用对象名选择器把样式限定在本卡片上，避免全局 QSS 污染；
        # 注意 Qt 的 QSS 不支持 !important，只能靠选择器精确 + 声明完整来生效。
        card.setStyleSheet(
            "QFrame#loginCard {"
            f" background-color: {COLOR_CARD};"
            " border: none;"
            f" border-radius: {CARD_RADIUS}px;"
            " }")

        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(64)          # 更大更淡：苹果式浮起感，不发灰
        shadow.setColor(QColor(0, 0, 0, 45))
        shadow.setOffset(0, 18)
        card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 44, 0, 28)
        card_layout.setSpacing(0)

        # 主内容块上下各一个弹性空间 → 整块在卡片内垂直居中
        card_layout.addStretch(1)

        # 公司名小字
        company = QLabel("昆明中远海运物流有限公司")
        company.setAlignment(Qt.AlignCenter)
        company.setStyleSheet(
            "border: none;"
            f" color: {COLOR_FOOT};"
            " font-family: 'Microsoft YaHei'; font-size: 9pt;")
        card_layout.addWidget(company)

        card_layout.addSpacing(20)

        # 主标题（自身在卡片内居中）+ 版本号独立小字挂在标题末尾
        card_layout.addLayout(self._build_title_row())

        card_layout.addSpacing(52)

        # 输入区：无文字标签，含义由占位符承担
        self.edt_user = self._create_field("请输入用户名")
        card_layout.addWidget(self.edt_user, alignment=Qt.AlignCenter)

        card_layout.addSpacing(18)

        self.edt_pwd = self._create_field("请输入密码", password=True)
        card_layout.addWidget(self.edt_pwd, alignment=Qt.AlignCenter)

        card_layout.addSpacing(52)

        # 登录按钮（与表单列同宽，苹果式整列按钮）
        self.btn_login = QPushButton("登 录")
        self.btn_login.setFixedSize(FIELD_W, FIELD_H)
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.setStyleSheet(f"""
            QPushButton {{
                border: none;
                background-color: {COLOR_BLUE};
                color: #ffffff;
                border-radius: {FIELD_RADIUS}px;
                font-family: 'Microsoft YaHei';
                font-size: 14pt;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {COLOR_BLUE_HOVER};
            }}
            QPushButton:pressed {{
                background-color: {COLOR_BLUE_PRESSED};
            }}
        """)
        self.btn_login.clicked.connect(self.check_login)
        card_layout.addWidget(self.btn_login, alignment=Qt.AlignCenter)

        card_layout.addStretch(1)

        # 将卡片加入外层布局并居中
        root.addStretch(1)
        root.addWidget(card, alignment=Qt.AlignCenter)
        root.addStretch(1)

    def _create_field(self, placeholder, password=False):
        """苹果式输入框：浅灰填充、无可见边框；聚焦转白 + 主题蓝描边。

        默认态也保留 1px 边框（与填充同色），这样聚焦时不会因边框出现而抖动。
        """
        edit = QLineEdit()
        edit.setFixedSize(FIELD_W, FIELD_H)
        edit.setPlaceholderText(placeholder)
        if password:
            edit.setEchoMode(QLineEdit.Password)

        edit.setStyleSheet(f"""
            QLineEdit {{
                background: {COLOR_FIELD_BG};
                border: 1px solid {COLOR_FIELD_BG};
                border-radius: {FIELD_RADIUS}px;
                padding: 0 18px;
                font-family: 'Microsoft YaHei';
                font-size: 16px;
                color: #1A2B4C;
                selection-background-color: {COLOR_FOCUS};
                selection-color: #ffffff;
            }}
            QLineEdit:hover {{
                background: {COLOR_FIELD_HOVER};
                border: 1px solid {COLOR_FIELD_HOVER};
            }}
            QLineEdit:focus {{
                background: {COLOR_CARD};
                border: 1px solid {COLOR_FOCUS};
            }}
        """)

        # 占位符是唯一的输入提示，单独压浅一档灰（QSS 无法设置占位符颜色，只能用调色板）
        role = getattr(QPalette, "PlaceholderText", None)
        if role is not None:
            pal = edit.palette()
            pal.setColor(role, QColor(COLOR_PLACEHOLDER))
            edit.setPalette(pal)
        return edit

    def check_login(self):
        u = self.edt_user.text().strip()
        p = self.edt_pwd.text().strip()
        if u in LOGIN_USERS and LOGIN_USERS[u] == p:
            self.accept()
        else:
            QMessageBox.warning(self, "验证失败", "用户名或密码输入错误！")
            self.edt_pwd.clear()
            self.edt_pwd.setFocus()
