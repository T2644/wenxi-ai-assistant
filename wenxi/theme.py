"""界面主题样式。"""
from __future__ import annotations

from pathlib import Path


def _icon(asset_dir: Path, name: str) -> str:
    return (asset_dir / "icons" / name).as_posix()


def build_stylesheet(asset_dir: Path) -> str:
    icons = asset_dir / "icons"
    check = _icon(asset_dir, "check_white.png")
    chevron = _icon(asset_dir, "chevron_down.png")
    return f"""
    * {{
        font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
    }}
    QWidget {{
        color: #243247;
        font-size: 13px;
    }}
    QMainWindow, QWidget#root {{
        background-color: #F4F6FB;
    }}
    QLabel {{
        background: transparent;
    }}
    QToolTip {{
        color: #FFFFFF;
        background-color: #1B2536;
        border: 1px solid #1B2536;
        border-radius: 7px;
        padding: 6px 9px;
        font-size: 12px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px 1px 2px 1px;
    }}
    QScrollBar::handle:vertical {{
        background: #CBD5E1;
        min-height: 36px;
        border-radius: 4px;
        margin: 0 2px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #94A3B8;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
        background: transparent;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
    }}
    QScrollBar::handle:horizontal {{
        background: #CBD5E1;
        min-width: 36px;
        border-radius: 4px;
        margin: 2px 0;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0;
        background: transparent;
    }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
    }}

    /* ---------------- 侧边栏 ---------------- */
    QFrame#sidebar {{
        background-color: #FFFFFF;
        border-right: 1px solid #E7ECF4;
    }}
    QLabel#brandName {{
        color: #111827;
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel#brandTagline {{
        color: #8A96A8;
        font-size: 11px;
    }}
    QPushButton#newChatButton {{
        background-color: #2563EB;
        color: #FFFFFF;
        border: none;
        border-radius: 11px;
        padding: 10px 14px;
        font-size: 13px;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#newChatButton:hover {{
        background-color: #1D4ED8;
    }}
    QPushButton#newChatButton:pressed {{
        background-color: #1E40AF;
    }}
    QPushButton#newChatButton:disabled {{
        background-color: #D8E2F2;
        color: #FFFFFF;
    }}
    QComboBox#promptTemplateCombo {{
        min-width: 112px;
        max-width: 150px;
        min-height: 18px;
        padding: 5px 26px 5px 9px;
        font-size: 11px;
    }}
    QListWidget#chatHistoryList {{
        border: none;
        background: transparent;
        outline: none;
        padding: 4px;
    }}
    QListWidget#chatHistoryList::item {{
        background: #FFFFFF;
        border: 1px solid #E3E9F2;
        border-radius: 6px;
        padding: 10px 11px;
        margin: 3px 1px;
        color: #344054;
    }}
    QListWidget#chatHistoryList::item:hover {{
        background: #F6F9FE;
        border-color: #CAD8EB;
    }}
    QListWidget#chatHistoryList::item:selected {{
        background: #EEF5FF;
        border-color: #8CB0F3;
        color: #1D4ED8;
    }}
    QListWidget#recycleBinList {{
        border: 1px solid #E4EAF2;
        border-radius: 6px;
        background: #FFFFFF;
        padding: 5px;
        outline: none;
    }}
    QListWidget#recycleBinList::item {{
        border: 1px solid #E7ECF3;
        border-radius: 5px;
        padding: 10px;
        margin: 3px;
        color: #344054;
    }}
    QListWidget#recycleBinList::item:selected {{
        background: #EEF5FF;
        border-color: #8CB0F3;
        color: #1D4ED8;
    }}
    QLabel#selectionCount {{
        color: #526176;
        font-size: 11px;
        font-weight: 600;
        min-width: 39px;
    }}
    QPushButton#batchDeleteButton {{
        background-color: #FEF3F2;
        border: 1px solid #FECDCA;
        border-radius: 6px;
        color: #B42318;
        padding: 4px 7px;
        font-size: 10px;
        font-weight: 600;
    }}
    QPushButton#batchDeleteButton:hover {{
        background-color: #FEE4E2;
        border-color: #FDA29B;
    }}
    QPushButton#batchDeleteButton:disabled {{
        background-color: #F5F7FA;
        color: #A0ABBB;
        border-color: #E7ECF3;
    }}
    QCheckBox#docSelectCheckbox {{
        spacing: 0;
        padding: 2px;
    }}
    QCheckBox#docSelectCheckbox::indicator {{
        width: 16px;
        height: 16px;
    }}
    QLabel#sectionTitle {{
        color: #64748B;
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#countBadge {{
        background-color: #EEF4FF;
        color: #2563EB;
        border-radius: 9px;
        padding: 1px 7px;
        font-size: 11px;
        font-weight: 600;
    }}
    QToolButton#iconButton {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 9px;
        padding: 6px;
    }}
    QToolButton#iconButton:hover {{
        background-color: #F2F6FD;
        border-color: #E0E9F7;
    }}
    QToolButton#iconButton:pressed {{
        background-color: #E8F0FD;
    }}
    QFrame#docItem {{
        background-color: #FFFFFF;
        border: 1px solid transparent;
        border-radius: 10px;
    }}
    QFrame#docItem:hover {{
        background-color: #F5F9FF;
        border-color: #E1EBFA;
    }}
    QLabel#fileBadge {{
        border-radius: 9px;
        color: #FFFFFF;
        font-size: 9px;
        font-weight: 700;
    }}
    QLabel#fileBadge[format="pdf"] {{ background-color: #E5484D; }}
    QLabel#fileBadge[format="docx"] {{ background-color: #2563EB; }}
    QLabel#fileBadge[format="pptx"] {{ background-color: #F97316; }}
    QLabel#fileBadge[format="xlsx"], QLabel#fileBadge[format="csv"] {{ background-color: #16A34A; }}
    QLabel#fileBadge[format="md"] {{ background-color: #7C3AED; }}
    QLabel#fileBadge[format="txt"] {{ background-color: #64748B; }}
    QLabel#fileBadge[format="html"], QLabel#fileBadge[format="url"] {{ background-color: #0D9488; }}
    QLabel#fileBadge[format="json"] {{ background-color: #D97706; }}
    QLabel#fileBadge[format="paste"] {{ background-color: #64748B; }}
    QLabel#docName {{
        color: #2D3A4F;
        font-size: 12px;
        font-weight: 500;
    }}
    QLabel#docMeta {{
        color: #93A0B4;
        font-size: 11px;
    }}
    QLabel#emptyDocs {{
        color: #96A2B4;
        font-size: 12px;
        padding: 16px 8px;
    }}
    QToolButton#docRemoveButton {{
        background: transparent;
        border: none;
        border-radius: 7px;
        padding: 4px;
    }}
    QToolButton#docRemoveButton:hover {{
        background-color: #FDECEC;
    }}
    QFrame#serviceCard {{
        background-color: #F8FAFD;
        border: 1px solid #EAF0F7;
        border-radius: 12px;
    }}
    QLabel#serviceTitle {{
        color: #475569;
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#serviceDetail {{
        color: #8A96A8;
        font-size: 11px;
    }}
    QLabel#statusDot {{
        border-radius: 4px;
        background-color: #B6C1D1;
    }}
    QLabel#statusDot[state="ok"] {{ background-color: #12B76A; }}
    QLabel#statusDot[state="warn"] {{ background-color: #F79009; }}
    QLabel#statusDot[state="off"] {{ background-color: #F04438; }}
    QLabel#privacyLabel {{
        color: #98A2B3;
        font-size: 11px;
    }}

    /* ---------------- 顶部 ---------------- */
    QLabel#pageTitle {{
        color: #111827;
        font-size: 20px;
        font-weight: 700;
    }}
    QLabel#pageSubtitle {{
        color: #7B879B;
        font-size: 12px;
    }}
    QPushButton#statusPill {{
        border-radius: 15px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 500;
        background-color: #F1F5F9;
        color: #64748B;
        border: 1px solid #E2E8F0;
    }}
    QPushButton#statusPill:hover {{
        border-color: #C8D5E8;
        background-color: #EDF2F9;
    }}
    QPushButton#statusPill[state="ok"] {{
        background-color: #ECFDF3;
        color: #067647;
        border-color: #ABEFC6;
    }}
    QPushButton#statusPill[state="warn"] {{
        background-color: #FFFAEB;
        color: #B54708;
        border-color: #FEDF89;
    }}
    QPushButton#statusPill[state="off"] {{
        background-color: #FEF3F2;
        color: #B42318;
        border-color: #FECDCA;
    }}

    /* ---------------- 欢迎页 ---------------- */
    QStackedWidget#bodyStack,
    QWidget#welcomePage,
    QWidget#chatPage,
    QWidget#scrollContent,
    QWidget#chatColumn {{
        background: transparent;
        border: none;
    }}
    QLabel#heroTitle {{
        color: #111827;
        font-size: 28px;
        font-weight: 700;
    }}
    QLabel#heroSubtitle {{
        color: #667085;
        font-size: 14px;
    }}
    QPushButton#suggestionCard {{
        background-color: #FFFFFF;
        color: #334155;
        border: 1px solid #E4EAF3;
        border-radius: 14px;
        padding: 14px 16px;
        font-size: 13px;
        text-align: left;
        min-height: 28px;
    }}
    QPushButton#suggestionCard:hover {{
        background-color: #F8FBFF;
        border-color: #AFC8FA;
        color: #1D4ED8;
    }}
    QPushButton#suggestionCard:pressed {{
        background-color: #EFF6FF;
    }}
    QLabel#welcomeHint {{
        color: #8A96A8;
        font-size: 12px;
    }}

    /* ---------------- 对话 ---------------- */
    QLabel#metaLabel {{
        color: #98A2B3;
        font-size: 11px;
    }}
    QLabel#assistantName {{
        color: #334155;
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#avatar {{
        background: transparent;
    }}
    QFrame#assistantCard {{
        background-color: #FFFFFF;
        border: 1px solid #E7ECF4;
        border-radius: 16px;
    }}
    QLabel#userBubble {{
        background-color: #2563EB;
        color: #FFFFFF;
        border-radius: 16px;
        padding: 11px 15px;
        font-size: 14px;
        selection-background-color: #93C5FD;
        selection-color: #0F172A;
    }}
    QTextBrowser#answerText {{
        background: transparent;
        border: none;
        padding: 0;
        color: #2A3548;
        font-size: 14px;
        selection-background-color: #D7E6FF;
        selection-color: #0F172A;
    }}
    QTextBrowser#answerText[state="loading"] {{
        color: #7B879B;
    }}
    QTextBrowser#answerText[state="error"] {{
        color: #B42318;
    }}
    QPushButton#copyButton {{
        background: transparent;
        border: none;
        color: #8A96A8;
        padding: 2px 4px;
        font-size: 11px;
    }}
    QPushButton#copyButton:hover {{
        color: #2563EB;
    }}
    QLabel#sourcesTitle {{
        color: #8A96A8;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#sourceChip {{
        background-color: #F7F9FC;
        color: #4B5B72;
        border: 1px solid #E5EBF4;
        border-radius: 10px;
        padding: 5px 9px;
        font-size: 11px;
        text-align: left;
    }}
    QPushButton#sourceChip:hover {{
        background-color: #EEF5FF;
        border-color: #B7CFF8;
        color: #1D4ED8;
    }}
    QLabel#noticeLabel {{
        background-color: #FFFAEB;
        color: #9A6700;
        border: 1px solid #FDE9B8;
        border-radius: 9px;
        padding: 6px 9px;
        font-size: 11px;
    }}
    QLabel#statusTag {{
        background-color: #FFFAEB;
        color: #B54708;
        border-radius: 8px;
        padding: 2px 7px;
        font-size: 10px;
    }}

    /* ---------------- 底部输入与导入 ---------------- */
    QFrame#composer {{
        background-color: #FFFFFF;
        border: 1px solid #DFE7F2;
        border-radius: 18px;
    }}
    QFrame#composer[focused="true"] {{
        border-color: #9DBAFF;
    }}
    QTextEdit#promptInput {{
        background: transparent;
        border: none;
        padding: 2px;
        color: #1F2937;
        font-size: 14px;
        selection-background-color: #D7E6FF;
        selection-color: #0F172A;
    }}
    QPushButton#sendButton {{
        background-color: #2563EB;
        border: none;
        border-radius: 21px;
        padding: 0;
    }}
    QPushButton#sendButton:hover {{
        background-color: #1D4ED8;
    }}
    QPushButton#sendButton:pressed {{
        background-color: #1E40AF;
    }}
    QPushButton#sendButton:disabled {{
        background-color: #D8E2F2;
    }}
    QToolButton#importButton {{
        background-color: #F5F8FD;
        color: #3B4A61;
        border: 1px solid #E3EBF6;
        border-radius: 10px;
        padding: 6px 25px 6px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QToolButton#importButton:hover {{
        background-color: #ECF4FF;
        border-color: #B9D2FC;
        color: #1D4ED8;
    }}
    QToolButton#importButton:pressed {{
        background-color: #E3EEFF;
    }}
    QToolButton#importButton::menu-indicator {{
        image: url("{chevron}");
        width: 12px;
        height: 12px;
        subcontrol-origin: padding;
        subcontrol-position: right center;
        right: 8px;
    }}
    QToolButton#webToggle {{
        background-color: transparent;
        color: #667085;
        border: 1px solid transparent;
        border-radius: 10px;
        padding: 6px 9px;
        font-size: 12px;
    }}
    QToolButton#webToggle:hover {{
        background-color: #F3F7FD;
    }}
    QToolButton#webToggle:checked {{
        background-color: #EDF5FF;
        color: #1D4ED8;
        border-color: #C5DDFB;
        font-weight: 600;
    }}
    QLabel#composerHint {{
        color: #A3ADBD;
        font-size: 11px;
    }}
    QFrame#progressRow {{
        background-color: #FFFFFF;
        border: 1px solid #E5ECF5;
        border-radius: 12px;
    }}
    QLabel#progressLabel {{
        color: #4B5B72;
        font-size: 12px;
    }}
    QProgressBar#progressBar {{
        background-color: #EAF0F8;
        border: none;
        border-radius: 3px;
        max-height: 6px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar#progressBar::chunk {{
        background-color: #2563EB;
        border-radius: 3px;
    }}
    QPushButton#progressCancel {{
        background: transparent;
        border: none;
        color: #8A96A8;
        padding: 2px 4px;
        font-size: 12px;
    }}
    QPushButton#progressCancel:hover {{
        color: #B42318;
    }}

    /* ---------------- 菜单 ---------------- */
    QMenu {{
        background-color: #FFFFFF;
        border: 1px solid #E1E8F2;
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        color: #334155;
        padding: 8px 26px 8px 10px;
        border-radius: 6px;
        font-size: 13px;
    }}
    QMenu::item:selected {{
        background-color: #EEF5FF;
        color: #1D4ED8;
    }}
    QMenu::item:disabled {{
        color: #98A2B3;
        background: transparent;
        padding-top: 4px;
        padding-bottom: 6px;
        font-size: 11px;
    }}
    QMenu::separator {{
        height: 1px;
        background-color: #EEF2F7;
        margin: 5px 8px;
    }}

    /* ---------------- 对话框 / 消息框 ---------------- */
    QDialog#settingsDialog {{
        background-color: #F7F9FC;
    }}
    QFrame#dialogSectionCard {{
        background-color: #FFFFFF;
        border: 1px solid #E7ECF4;
        border-radius: 14px;
    }}
    QTextEdit#dialogTextEdit {{
        background-color: #FFFFFF;
        border: 1px solid #DCE4EF;
        border-radius: 10px;
        padding: 8px;
        color: #243247;
        font-size: 13px;
        selection-background-color: #D7E6FF;
        selection-color: #0F172A;
    }}
    QTextEdit#dialogTextEdit:focus {{
        border-color: #7DA2F7;
    }}
    QLabel#dialogTitle {{
        color: #111827;
        font-size: 21px;
        font-weight: 700;
    }}
    QLabel#dialogSubtitle {{
        color: #7B879B;
        font-size: 12px;
    }}
    QLabel#sectionLabel {{
        color: #344054;
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#fieldLabel {{
        color: #475467;
        font-size: 12px;
    }}
    QLabel#hintLabel {{
        color: #8A96A8;
        font-size: 11px;
    }}
    QLineEdit {{
        background-color: #FFFFFF;
        border: 1px solid #DCE4EF;
        border-radius: 9px;
        padding: 8px 11px;
        min-height: 20px;
        color: #243247;
        font-size: 13px;
        selection-background-color: #D7E6FF;
        selection-color: #0F172A;
    }}
    QLineEdit:hover {{
        border-color: #B9CCF8;
    }}
    QLineEdit:focus {{
        border-color: #7DA2F7;
        background-color: #FFFFFF;
    }}
    QLineEdit:read-only {{
        background-color: #F1F5FB;
        color: #667085;
    }}
    QComboBox {{
        background-color: #FFFFFF;
        border: 1px solid #DCE4EF;
        border-radius: 9px;
        padding: 8px 28px 8px 11px;
        min-height: 20px;
        color: #243247;
        font-size: 13px;
    }}
    QComboBox:hover {{
        border-color: #B9CCF8;
    }}
    QComboBox:focus {{
        border-color: #7DA2F7;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 28px;
    }}
    QComboBox::down-arrow {{
        image: url("{chevron}");
        width: 12px;
        height: 12px;
    }}
    QComboBox QAbstractItemView {{
        background-color: #FFFFFF;
        border: 1px solid #E1E8F2;
        border-radius: 6px;
        padding: 4px;
        outline: 0;
        selection-background-color: #EEF5FF;
        selection-color: #1D4ED8;
    }}
    QCheckBox {{
        color: #344054;
        font-size: 13px;
        spacing: 8px;
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border: 1px solid #C8D3E3;
        border-radius: 5px;
        background-color: #FFFFFF;
    }}
    QCheckBox::indicator:hover {{
        border-color: #8FB1F5;
    }}
    QCheckBox::indicator:checked {{
        background-color: #2563EB;
        border-color: #2563EB;
        image: url("{check}");
    }}
    QPushButton {{
        background-color: #FFFFFF;
        color: #334155;
        border: 1px solid #DCE4EF;
        border-radius: 9px;
        padding: 8px 14px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: #F6F9FF;
        border-color: #B6CCF8;
        color: #1D4ED8;
    }}
    QPushButton:pressed {{
        background-color: #ECF3FE;
    }}
    QPushButton:disabled {{
        background-color: #F5F7FB;
        color: #A0ABBB;
        border-color: #E7ECF3;
    }}
    QPushButton#primaryButton {{
        background-color: #2563EB;
        color: #FFFFFF;
        border: none;
        font-weight: 600;
        padding: 9px 18px;
    }}
    QPushButton#primaryButton:hover {{
        background-color: #1D4ED8;
        color: #FFFFFF;
    }}
    QPushButton#primaryButton:pressed {{
        background-color: #1E40AF;
    }}
    QPushButton#secondaryButton {{
        background-color: #FFFFFF;
        color: #475467;
    }}
    QPushButton#dangerButton {{
        background-color: #D92D20;
        color: #FFFFFF;
        border: none;
        font-weight: 600;
    }}
    QPushButton#dangerButton:hover {{
        background-color: #B42318;
        color: #FFFFFF;
    }}
    QMessageBox {{
        background-color: #FFFFFF;
    }}
    QMessageBox QLabel {{
        color: #344054;
        font-size: 13px;
    }}
    QMessageBox QPushButton {{
        min-width: 78px;
    }}
    QLabel#testStatus {{
        color: #7B879B;
        font-size: 12px;
    }}
    QLabel#testStatus[state="ok"] {{ color: #067647; }}
    QLabel#testStatus[state="off"] {{ color: #B42318; }}
    QLabel#errorLabel {{
        color: #B42318;
        font-size: 12px;
    }}

    /* ---------------- 浮层 ---------------- */
    QLabel#toast {{
        background-color: #172033;
        color: #FFFFFF;
        border-radius: 12px;
        padding: 10px 18px;
        font-size: 13px;
    }}
    QLabel#toast[kind="success"] {{ background-color: #0F766E; }}
    QLabel#toast[kind="error"] {{ background-color: #B42318; }}
    QFrame#dropOverlay {{
        background-color: rgba(15, 23, 42, 150);
        border: none;
        border-radius: 0;
    }}
    QFrame#dropCard {{
        background-color: #FFFFFF;
        border: 2px dashed #2563EB;
        border-radius: 20px;
    }}
    QLabel#dropTitle {{
        color: #1D4ED8;
        font-size: 21px;
        font-weight: 700;
    }}
    QLabel#dropSubtitle {{
        color: #667085;
        font-size: 13px;
    }}
    QLabel#dropIcon {{
        background-color: #EFF5FF;
        border-radius: 28px;
    }}
    """
