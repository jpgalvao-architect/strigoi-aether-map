# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSignalBlocker
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QSlider, QVBoxLayout

from app.core.i18n import Verbatim, language, tr
from app.core.models import BossIntelligenceSettings
from app.infrastructure.storage import PACKAGE, atomic_json
from app.modules.boss_intelligence.catalog import read_catalog
from app.modules.boss_intelligence.replay import Replay, load_recording
from app.ui.boss_overlay import BossCard, countdown
from app.ui.localized_widgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QLineEdit, QSpinBox, QWidget,
)
from app.ui.widgets import button, label, page_header


CHECKS = {
    'capture': 'Captura passiva de chefes',
    'overlay': 'Mostrar overlay de chefes',
    'prediction': 'Mostrar previsões de mecânicas',
    'sound': 'Som de mecânicas',
    'tts': 'Leitura de mecânicas em voz alta',
    'sync': 'Live Sync de chefes',
    'record': 'Permitir gravação local de encontros',
    'diagnostics': 'Mostrar diagnóstico da captura',
    'compact': 'Modo compacto dos chefes',
    'hide_after_combat': 'Ocultar overlay após o combate',
    'show_instructions': 'Mostrar instruções de mecânicas',
    'suppress_estimates': 'Suprimir alertas estimados',
}
STATUSES = {
    'off': 'Captura de chefes desligada',
    'waiting': 'Aguardando conexão do jogo',
    'reading': 'Captura de chefes em execução',
    'unavailable': 'Captura indisponível. Confira as permissões e o adaptador.',
    'legacy': 'O coletor ativo é anterior à leitura de HP de chefes.',
    'missing_npcap': 'Npcap ausente. Replay e Live Sync continuam disponíveis.',
}


class ReplayLab(QGroupBox):
    def __init__(self, service):
        super().__init__('Replay Lab de chefes')
        self.service = service
        self.replay = None
        self.target = None
        self.anchor = self.anchor_position = 0
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.advance)
        layout = QVBoxLayout(self)
        files = QHBoxLayout()
        files.addWidget(button('Abrir replay de chefe', self.open))
        files.addWidget(button('Carregar demonstração sintética', self.demo))
        self.export = button('Exportar gravação anônima', self.save)
        files.addWidget(self.export)
        layout.addLayout(files)
        tools = QHBoxLayout()
        tools.addWidget(button('Reproduzir', self.play))
        tools.addWidget(button('Pausar', self.pause))
        tools.addWidget(button('Voltar 5 s', lambda: self.skip(-5000)))
        tools.addWidget(button('Avançar 5 s', lambda: self.skip(5000)))
        self.speed = QComboBox()
        for speed in (.5, 1, 2, 4):
            self.speed.addItem(Verbatim(f'{speed:g}×'), speed)
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(self.reanchor)
        tools.addWidget(self.speed)
        layout.addLayout(tools)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName(tr('Posição do replay'))
        self.slider.setEnabled(False)
        self.slider.sliderMoved.connect(self.seek)
        layout.addWidget(self.slider)
        self.status = label('', 'subtitle', True)
        layout.addWidget(self.status)
        self.comparison = label('', 'subtitle', True)
        layout.addWidget(self.comparison)
        self.card = BossCard()
        layout.addWidget(self.card)
        self.card.hide()
        service.updated.connect(self.refresh_availability)

    def refresh_availability(self):
        available = self.service.prefs.enabled and self.service.prefs.record
        self.export.setEnabled(available and bool(self.service.recorder or self.service.saved))
        if not self.service.prefs.enabled:
            self.pause()
            self.target = None

    def open(self):
        path, _ = QFileDialog.getOpenFileName(self, tr('Abrir replay de chefe'), '', 'JSON (*.json)')
        if path:
            self.load(Path(path))

    def demo(self):
        self.load(PACKAGE / 'data/boss_demo_replay.json')

    def load(self, path):
        try:
            recording = load_recording(path)
            catalog = self.service.catalog
            if recording.synthetic:
                catalog = read_catalog(PACKAGE / 'data/boss_demo_catalog.json').merged(catalog)
        except (ValueError, OSError):
            self.status.setText('Arquivo de replay inválido')
            return
        self.pause()
        self.replay = Replay(recording, catalog)
        self.slider.setRange(0, self.replay.duration)
        self.slider.setEnabled(bool(self.replay.duration))
        self.card.show()
        matches = self.replay.compare()
        if matches:
            mean = round(sum(abs(delta) for _, delta in matches) / len(matches))
            self.comparison.setText(Verbatim(tr('{count} previsões comparadas · desvio médio {ms} ms').format(
                count=len(matches), ms=mean)))
        else:
            self.comparison.setText('Sem pares de previsão e confirmação na gravação')
        self.seek(0)

    def save(self):
        recording = self.service.recording()
        if recording is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr('Exportar gravação anônima'),
                                              'encontro-azphelumbra.json', 'JSON (*.json)')
        if not path:
            return
        try:
            atomic_json(Path(path), recording.model_dump(mode='json', exclude_defaults=True))
        except OSError:
            self.status.setText('Falha ao exportar a gravação')
            return
        self.status.setText('Gravação anônima exportada')

    def seek(self, position):
        if self.replay:
            self.target = position
            if self.step(position):
                self.target = None
            elif not self.timer.isActive():
                self.timer.start()

    def step(self, position):
        complete = self.replay.seek(position)
        if complete:
            self.reanchor()
        self.render()
        return complete

    def render(self):
        origin = 'Replay sintético' if self.replay.recording.synthetic else 'Replay local'
        position = self.replay.position
        self.slider.setValue(position)
        self.card.render(self.replay.engine.view(position, predict=self.service.prefs.prediction),
                         position, self.service.prefs, origin=origin)
        self.status.setText(Verbatim(f'{tr(origin)} · {countdown(position)} / {countdown(self.replay.duration)}'))

    def skip(self, delta):
        if self.replay:
            self.seek(self.replay.position + delta)

    def reanchor(self):
        if self.replay:
            self.anchor = self.service.clock()
            self.anchor_position = self.replay.position

    def play(self):
        if not self.replay:
            return
        if self.replay.position >= self.replay.duration:
            self.seek(0)
        self.reanchor()
        self.playing = True
        self.timer.start()

    def pause(self):
        self.playing = False
        self.timer.stop()

    def advance(self):
        if self.target is not None:
            if self.step(self.target):
                self.target = None
                if not self.playing:
                    self.timer.stop()
            return
        position = self.anchor_position + round((self.service.clock() - self.anchor) * self.speed.currentData())
        self.replay.seek(position)
        self.render()
        if position >= self.replay.duration:
            self.pause()


class BossPage(QWidget):
    def __init__(self, service, overlay):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.addWidget(page_header('Chefes', 'Configure o overlay de HP e mecânicas e teste encontros no Replay Lab.'))
        self.controls = BossControls(service, overlay)
        layout.addWidget(self.controls)
        layout.addStretch()


class BossControls(QGroupBox):
    def __init__(self, service, overlay):
        super().__init__('Inteligência de chefes')
        self.service, self.overlay = service, overlay
        self.candidate_key = None
        self.profiles = None
        layout = QVBoxLayout(self)
        self.master = QCheckBox('Habilitar inteligência de chefes experimental')
        self.master.toggled.connect(lambda enabled: self.setting('enabled', enabled))
        layout.addWidget(self.master)
        self.body = QWidget()
        layout.addWidget(self.body)
        body = QVBoxLayout(self.body)
        self.status = label('', 'subtitle', True)
        body.addWidget(self.status)
        toggles = QGridLayout()
        self.checks = {}
        for i, (key, caption) in enumerate(CHECKS.items()):
            check = self.checks[key] = QCheckBox(caption)
            check.toggled.connect(lambda value, key=key: self.setting(key, value))
            toggles.addWidget(check, i // 2, i % 2)
        body.addLayout(toggles)
        form = QFormLayout()
        self.spins = {}
        for key, caption, lo, hi, factor, suffix in (
                ('opacity', 'Opacidade do overlay de chefes', 30, 100, 100, '%'),
                ('scale', 'Escala do overlay de chefes', 75, 200, 100, '%'),
                ('volume', 'Volume de mecânicas', 0, 100, 100, '%'),
                ('lead_seconds', 'Antecedência dos alertas de chefes', 0, 60, 1, ' s')):
            spin = QSpinBox()
            spin.setRange(lo, hi)
            spin.setSuffix(suffix)
            spin.valueChanged.connect(lambda value, key=key, factor=factor:
                                      self.setting(key, value / factor if factor > 1 else value))
            self.spins[key] = (spin, factor)
            form.addRow(caption, spin)
        self.role = QComboBox()
        for caption, value in (('Todas as funções', 'all'), ('Tanque', 'tank'),
                               ('Curandeiro', 'healer'), ('Dano', 'damage')):
            self.role.addItem(caption, value)
        self.role.currentIndexChanged.connect(lambda _: self.setting('role', self.role.currentData()))
        form.addRow('Função nos alertas de chefes', self.role)
        self.voice = QLineEdit()
        self.voice.setMaxLength(100)
        self.voice.editingFinished.connect(lambda: self.setting('voice', self.voice.text().strip()))
        form.addRow('Nome da voz do sistema (opcional)', self.voice)
        self.muted = {}
        for key, caption in (('muted_bosses', 'IDs dos chefes silenciados'),
                             ('muted_mechanics', 'IDs das mecânicas silenciadas')):
            control = QLineEdit()
            control.setMaxLength(512)
            control.editingFinished.connect(lambda key=key, control=control: self.setting(
                key, [part.strip() for part in control.text().split(',') if part.strip()][:128]))
            self.muted[key] = control
            form.addRow(caption, control)
        body.addLayout(form)
        categories = QHBoxLayout()
        self.categories = {}
        for key, caption in (('info', 'Informativo'), ('warning', 'Atenção'), ('critical', 'Crítico')):
            check = self.categories[key] = QCheckBox(caption)
            check.toggled.connect(lambda _: self.setting('severities', {
                category for category, item in self.categories.items() if item.isChecked()}))
            categories.addWidget(check)
        body.addLayout(categories)
        self.target = QComboBox()
        self.profile = QComboBox()
        targets = QFormLayout()
        targets.addRow('Alvo monitorado', self.target)
        targets.addRow('Catálogo para o alvo manual', self.profile)
        body.addLayout(targets)
        actions = QHBoxLayout()
        actions.addWidget(button('Acompanhar alvo', self.select_target))
        self.edit = QCheckBox('Editar posição e tamanho do overlay')
        self.edit.toggled.connect(overlay.edit)
        actions.addWidget(self.edit)
        actions.addWidget(button('Restaurar preferências de chefes', self.reset))
        body.addLayout(actions)
        files = QHBoxLayout()
        files.addWidget(button('Carregar catálogo de chefes JSON', self.import_catalog))
        self.catalog = label('', 'subtitle', True)
        files.addWidget(self.catalog, 1)
        body.addLayout(files)
        self.metrics = label('', 'subtitle', True)
        body.addWidget(self.metrics)
        self.lab = ReplayLab(service)
        body.addWidget(self.lab)
        service.updated.connect(self.refresh)
        self.refresh()

    def setting(self, key, value):
        if getattr(self.service.prefs, key) == value:
            return
        setattr(self.service.prefs, key, value)
        self.service.context.save()

    def reset(self):
        self.service.context.prefs.boss_intelligence = BossIntelligenceSettings()
        self.service.context.save()

    def import_catalog(self):
        path, _ = QFileDialog.getOpenFileName(self, tr('Carregar catálogo de chefes JSON'), '', 'JSON (*.json)')
        if path and self.service.load_catalog(Path(path)) and self.lab.replay:
            catalog = self.service.catalog
            if self.lab.replay.recording.synthetic:
                catalog = read_catalog(PACKAGE / 'data/boss_demo_catalog.json').merged(catalog)
            position = self.lab.replay.position
            self.lab.pause()
            self.lab.replay = Replay(self.lab.replay.recording, catalog)
            self.lab.seek(position)

    def select_target(self):
        self.service.select(self.target.currentData(), self.profile.currentData())

    def refresh(self):
        prefs = self.service.prefs
        self.body.setVisible(prefs.enabled)
        for check, value in [(self.master, prefs.enabled), (self.edit, self.overlay.editing),
                             *((check, getattr(prefs, key)) for key, check in self.checks.items()),
                             *((check, key in prefs.severities) for key, check in self.categories.items())]:
            if check.isChecked() != value:
                with QSignalBlocker(check):
                    check.setChecked(value)
        if not prefs.enabled:
            return
        for key, (control, factor) in self.spins.items():
            with QSignalBlocker(control):
                control.setValue(round(getattr(prefs, key) * factor))
        with QSignalBlocker(self.role):
            self.role.setCurrentIndex(self.role.findData(prefs.role))
        for control, value in [(self.voice, prefs.voice),
                               *((control, ', '.join(getattr(prefs, key))) for key, control in self.muted.items())]:
            if not control.hasFocus() and control.text() != value:
                control.setText(value)
        self.status.setText(STATUSES[self.service.status])
        self.edit.setEnabled(prefs.overlay)
        candidates = self.service.engine.candidates()[:80]
        # Retain order during a pull. Only membership changes rebuild the dropdown.
        key = frozenset(candidates), language()
        if key != self.candidate_key:
            selection = self.target.currentData() or self.service.engine.selected
            self.candidate_key = key
            self.target.clear()
            self.target.addItem('Seleção automática de chefes', None)
            for actor, npc in candidates:
                self.target.addItem(Verbatim(tr('NPC {id} · entidade {actor}').format(id=npc, actor=actor)), actor)
            self.target.setCurrentIndex(max(0, self.target.findData(selection)))
        key = id(self.service.catalog), language()
        if key != self.profiles:
            self.profiles = key
            self.profile.clear()
            self.profile.addItem('Sem perfil manual', None)
            for profile in self.service.catalog.encounters:
                if not profile.npc_codes:
                    self.profile.addItem(Verbatim(profile.name.for_language(language())), profile.id)
        self.catalog.setText('Catálogo inválido. O catálogo ativo foi preservado.' if self.service.catalog_error else
                             Verbatim(tr('Catálogo {version}').format(version=self.service.catalog.version)))
        self.metrics.setVisible(prefs.diagnostics)
        if prefs.diagnostics:
            counts = self.service.counts
            self.metrics.setText(Verbatim(tr('NPCs {seen} · HP {hp} · habilidades {cast} · lacunas {gap} · inválidos {bad}')
                                          .format(seen=counts['seen'], hp=counts['hp'], cast=counts['cast'],
                                                  gap=counts['gap'], bad=counts['rejected'])))
