# SPDX-License-Identifier: GPL-3.0-only
from array import array
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import sys
import wave

from PySide6.QtCore import QPoint, Qt, QLocale
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QProgressBar, QSizeGrip, QVBoxLayout, QWidget

from app.core.i18n import Verbatim, language, tr
from app.infrastructure.storage import PACKAGE
from app.ui.hud import HUD_STYLE, HudSurface
from app.ui.widgets import label

STATES = {
    'detected': 'Detectado', 'engaged': 'Em combate', 'invulnerable': 'Invulnerável',
    'enraged': 'Em fúria', 'defeated': 'Derrotado', 'reset': 'Encontro reiniciado',
    'wipe': 'Grupo derrotado',
}
CONFIDENCE = {'confirmed': 'Confirmada', 'predicted': 'Prevista', 'estimated': 'Estimada'}


def countdown(ms):
    seconds = max(0, (ms + 999) // 1000)
    return f'{seconds // 60}:{seconds % 60:02d}'


class HealthBar(QProgressBar):
    def __init__(self):
        super().__init__()
        self.setRange(0, 1000)
        self.setTextVisible(False)
        self.setFixedHeight(8)
        self.thresholds = ()
        self.setStyleSheet('QProgressBar {background: #322c41; border: 0; border-radius: 4px;}'
                           'QProgressBar::chunk {background: #b59aeb; border-radius: 4px;}')

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        for percent in self.thresholds:
            x = round(self.width() * percent / 100)
            painter.fillRect(x, 0, 2, self.height(), QColor('#f5dfad'))


class BossCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(3)
        self.heading = label('', 'title', True)
        self.state = label('', 'subtitle')
        self.hp = label('')
        self.bar = HealthBar()
        self.active = label('', 'subtitle', True)
        self.next = label('', 'subtitle', True)
        self.instruction = label('', 'subtitle', True)
        self.detail = label('', 'subtitle', True)
        for field in (self.heading, self.state, self.hp, self.active, self.next, self.instruction, self.detail):
            field.setTextFormat(Qt.TextFormat.PlainText)
        for widget in (self.heading, self.state, self.hp, self.bar, self.active, self.next,
                       self.instruction, self.detail):
            layout.addWidget(widget)

    def render(self, view, now, prefs, *, origin='', alert=None):
        self.heading.setVisible(True)
        if view is None:
            self.heading.setText('Aguardando um chefe')
            for field in (self.state, self.hp, self.bar, self.active, self.next, self.instruction, self.detail):
                field.hide()
            return
        profile = view.profile
        name = profile.name.for_language(language()) if profile else tr('NPC {id}').format(id=view.npc)
        self.heading.setText(Verbatim(f'{name} · {tr(origin)}' if origin else name))
        state = tr(STATES[view.state])
        if view.partial:
            state += f' · {tr("Leitura parcial")}'
        if profile and view.phase:
            phase = next((p for p in profile.phases if p.id == view.phase), None)
            if phase:
                state += f' · {phase.name.for_language(language())}'
        self.state.setText(Verbatim(state))
        self.state.show()
        fmt = QLocale().toString
        if view.hp is None:
            self.hp.setText('HP indisponível')
        elif view.percent is None:
            self.hp.setText(Verbatim(tr('{hp} HP').format(hp=fmt(view.hp))))
        else:
            self.hp.setText(Verbatim(f'{fmt(view.hp)} / {fmt(view.maximum)} HP · {fmt(view.percent, "f", 1)}%'))
        self.hp.show()
        self.bar.setVisible(view.percent is not None)
        if view.percent is not None:
            thresholds = (tuple(p.below for p in profile.phases if p.below)
                          if profile and profile.validation == 'validated' else ())
            if thresholds != self.bar.thresholds:
                self.bar.thresholds = thresholds
                self.bar.update()
            self.bar.setValue(round(view.percent * 10))

        cue = view.current
        if cue:
            self.active.setText(Verbatim(self.cue_text(cue)))
        elif view.announced_skill:
            self.active.setText(Verbatim(tr('Habilidade anunciada #{code}').format(code=view.announced_skill)))
        self.active.setVisible(bool(cue or view.announced_skill))
        upcoming = view.upcoming if prefs.prediction else None
        self.next.setText(Verbatim(tr('Próxima: {cue} · {time}').format(
            cue=self.cue_text(upcoming), time=countdown(upcoming.at - now))) if upcoming else 'Próxima mecânica desconhecida')
        self.next.show()
        cue = alert.cue if alert else cue or upcoming
        instruction = cue.rule.instructions if cue and prefs.show_instructions else None
        applies = not cue or prefs.role == 'all' or cue.rule.role in ('all', prefs.role)
        self.instruction.setVisible(bool(instruction and applies))
        if instruction and applies:
            self.instruction.setText(Verbatim(instruction.for_language(language())))
        self.active.setStyleSheet('color: #ffc887; font-weight: 600;' if alert else '')
        details = []
        if view.elapsed_ms is not None:
            details.append(tr('Combate {time}').format(time=countdown(view.elapsed_ms)))
        if view.ttk_ms is not None:
            details.append(tr('Derrota estimada {time}').format(time=countdown(view.ttk_ms)))
        if view.deadline_ms is not None:
            details.append(tr('Limite do chefe {time}').format(time=countdown(view.deadline_ms - now)))
        if view.shield is not None:
            details.append(tr('Escudo {hp}').format(hp=fmt(view.shield)))
        if profile and profile.level is not None:
            details.append(tr('Nível {level}').format(level=profile.level))
        self.detail.setVisible(not prefs.compact and bool(details))
        self.detail.setText(Verbatim(' · '.join(details)))

    @staticmethod
    def cue_text(cue):
        return f'{cue.rule.name.for_language(language())} · {tr(CONFIDENCE[cue.confidence])}'


class BossOverlay(HudSurface):
    def __init__(self, service):
        self.editing = False
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus |
                         Qt.WindowType.WindowTransparentForInput)
        self.service = service
        self.drag = None
        self.last_geometry = None
        self.setWindowTitle('Inteligência de chefes')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.card = BossCard(self)
        self.grip = QSizeGrip(self)
        layout.addWidget(self.card)
        layout.addWidget(self.grip, 0, Qt.AlignmentFlag.AlignRight)
        self.grip.hide()
        service.updated.connect(self.refresh)

    def apply_overlay_visibility(self):
        if self.editing:
            QWidget.setVisible(self, True)
        else:
            super().apply_overlay_visibility()

    def edit(self, enabled):
        prefs = self.service.prefs
        if self.editing and not enabled:
            prefs.position = (self.x(), self.y())
            prefs.width = max(250, min(800, round(self.width() / prefs.scale)))
        self.editing = bool(enabled and prefs.enabled and prefs.overlay)
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, not self.editing)
        self.grip.setVisible(self.editing)
        self.refresh()
        if not enabled:
            self.service.context.save()

    def refresh(self):
        prefs = self.service.prefs
        if not prefs.enabled or not prefs.overlay:
            self.editing = False
            self.hide()
            return
        now = self.service.clock()
        view = self.service.view or self.service.remote
        if not self.editing and (not view or (prefs.hide_after_combat and
                                             view.ended_at is not None and now - view.ended_at > 5000)):
            self.hide()
            return
        settings = (prefs.position, prefs.width, prefs.scale, prefs.opacity)
        if settings != self.last_geometry:
            self.last_geometry = settings
            self.setWindowOpacity(prefs.opacity)
            self.setMinimumWidth(round(250 * prefs.scale))
            self.resize(round(prefs.width * prefs.scale), self.sizeHint().height())
            self.setStyleSheet(HUD_STYLE + f' QLabel {{font-size: {round(12*prefs.scale)}px;}}'
                               f' QLabel#title {{font-size: {round(15*prefs.scale)}px; font-weight: 600;}}')
            screen = QGuiApplication.primaryScreen()
            if screen:
                desktop = screen.availableGeometry()
                target = QPoint(*prefs.position) if prefs.position else desktop.topRight() + QPoint(-self.width()-18, 50)
                if not QGuiApplication.screenAt(target):
                    target = desktop.topLeft() + QPoint(25, 40)
                self.move(target)
        if not self.editing:
            self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, True)
        self.card.render(view, now, prefs, origin='Ao vivo pelo caller' if view is self.service.remote else '',
                         alert=self.service.alerts.visible)
        self.show()

    def mousePressEvent(self, event):
        if self.editing and event.button() == Qt.MouseButton.LeftButton:
            self.drag = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.drag is not None and self.editing:
            self.move(event.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, _):
        self.drag = None


class BossAudio:
    def __init__(self, service, parent):
        self.service = service
        self.parent = parent
        self.tts = None
        self.audio = self.playback = None
        service.cue.connect(self.play)
        service.context.changed.connect(self.preferences_changed)

    def play(self, cue):
        prefs = self.service.prefs
        if prefs.tts:
            try:
                from PySide6.QtTextToSpeech import QTextToSpeech
                if self.tts is None and QTextToSpeech.availableEngines():
                    self.tts = QTextToSpeech(self.parent)
                if self.tts and self.tts.state() == QTextToSpeech.State.Ready:
                    self.tts.setVolume(prefs.volume)
                    chosen = next((voice for voice in self.tts.availableVoices() if voice.name() == prefs.voice), None)
                    if chosen:
                        self.tts.setVoice(chosen)
                    if not chosen:
                        self.tts.setLocale(QLocale(language()))
                    sentence = cue.rule.instructions if prefs.show_instructions else None
                    self.tts.say((sentence or cue.rule.name).for_language(language()))
                    return
                if self.tts and self.tts.state() == QTextToSpeech.State.Speaking:
                    return
            except (ImportError, RuntimeError):
                pass
        if prefs.sound and sys.platform == 'win32' and (self.playback is None or self.playback.done()):
            if self.audio is None:
                self.audio = ThreadPoolExecutor(max_workers=1, thread_name_prefix='boss-sound')
            self.playback = self.audio.submit(self.play_tone, prefs.volume)

    @staticmethod
    def play_tone(volume):
        import winsound

        try:
            with wave.open(str(PACKAGE / 'assets/boss-alert.wav'), 'rb') as source:
                params = source.getparams()
                samples = array('h', source.readframes(params.nframes))
            output = BytesIO()
            with wave.open(output, 'wb') as audio:
                audio.setparams(params)
                audio.writeframes(array('h', (int(sample * volume) for sample in samples)).tobytes())
            winsound.PlaySound(output.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError, wave.Error):
            return

    def preferences_changed(self):
        if self.tts and (not self.service.prefs.enabled or not self.service.prefs.tts):
            self.tts.stop()

    def stop(self):
        if self.audio:
            self.audio.shutdown(wait=False, cancel_futures=True)
            self.audio = self.playback = None
        if self.tts:
            self.tts.stop()
