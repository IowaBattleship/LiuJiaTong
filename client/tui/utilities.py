from textual.app import ComposeResult
from textual.containers import Horizontal, Container, VerticalScroll
from textual.events import Key
from textual.screen import ModalScreen
from textual.widgets import Button, Markdown, Static

GAME_RULE = """
# 🃏 游戏说明

### 牌面简写
* `F`：过牌
* `B`：`10`
* `0`：小王
* `1`：大王

### 特殊规则
* **王炸判定**：≥4 张纯大小王视为 8 张炸弹
  * 含有小王 → 视为纯小王炸
  * 全为大王 → 视为纯大王炸

### 快捷键
* `Tab`：自动补全当前输入
* `C`：清空当前输入
* `Q`：退出游戏
* `Ctrl+A`：开启/关闭自动出牌
* `Esc`：关闭此页面

# 💬 聊天室说明

* **直接发送文本**：发送文本至房间内所有玩家及旁观者
* `/v[oice] <语音ID/标签>`：发送方言语音（随机男女声，允许忽略前导零）
* `/l[ist]`：打印语音ID与标签表
* `/p[layed]`：统计已打出的`5`/`B`/`K`数量
* `/h[elp]`：打印命令行帮助
"""

VOICES = """
# 🔊 语音标签及其对应ID

01：不好意思，我要离开会！

02：别吵，别吵，专心打牌吧！

03：不要走决战到天亮！

04：都是本地人交个朋友吧！

05：跟你搭档真倒霉！

06：坑爹啊，会玩吗？

07：快点吧，我等到花儿都谢了！

08：你快走，别管我！

09：你是MM还是GG？

10：牌不好！

11：让他出！

12：让我收拾他！

13：我要不起，你压住他！

14：我要走了，下次再玩吧！

15：小意思，这些赏你的！

16：要输了，你快走吧！

17：有炸弹没？

18：晕！打错牌了！

19：这牌打得也太给力了吧！

20：抓分啊！
"""

class RuleModal(ModalScreen):
    DEFAULT_CSS = """
    RuleModal {
        align: center middle;
        background: rgba(0, 0, 0, 0.6);
    }

    #modal_container {
        width: 80%;
        max-width: 112;
        height: 90%;
        max-height: 40;
        padding: 1 2;
        border: round $surface-lighten-2;
        background: $surface;
    }

    #rule_scroll {
        width: 100%;
        height: 1fr;
    }

    #columns {
        height: auto;
    }

    .rule_column {
        width: 1fr;
        height: auto;
        padding: 0 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Container(id="modal_container"):
            with VerticalScroll(id="rule_scroll"):
                with Horizontal(id="columns"):
                    with Container(classes="rule_column"):
                        yield Markdown(GAME_RULE)
                    with Container(classes="rule_column"):
                        yield Markdown(VOICES)

    def on_key(self, env: Key):
        if env.key == "escape":
            self.dismiss()

class QuitConfirmModal(ModalScreen[bool]):
    DEFAULT_CSS = """
    QuitConfirmModal {
        align: center middle;
        background: rgba(0, 0, 0, 0.6);
    }

    #confirm_container {
        width: 40;
        height: 11;
        padding: 1 2;
        content-align: center middle;
        background: $surface;
    }

    #confirm_message {
        height: 3;
        margin-bottom: 1;
        content-align: center middle;
        text-align: center;
    }

    #button_row {
        height: 3;
        align: center middle;
    }

    QuitConfirmModal Button {
        min-width: 10;
        margin: 0 2;
    }
    """

    def compose(self) -> ComposeResult:
        with Container(id="confirm_container"):
            yield Static("确定要退出游戏吗？", id="confirm_message")
            with Horizontal(id="button_row"):
                yield Button("是", variant="error", id="yes")
                yield Button("否", variant="primary", id="no")

    def on_mount(self):
        self.query_one("#no").focus()

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "yes":
            self.dismiss(True)
        else:
            self.dismiss(False)

    def on_key(self, event: Key):
        if event.key == "escape":
            self.dismiss(False)
        elif event.key == "left":
            self.query_one("#yes").focus()
            event.stop()
        elif event.key == "right":
            self.query_one("#no").focus()
            event.stop()
