#!/usr/bin/python -I
"""PDP Afterglow 0e6f:0315. Sin argumentos abre Qt."""
import sys, time, json
from pathlib import Path

state = Path.home()/".config/afterglow-pdp/led.json"
colors = dict(rojo="ff0000", verde="00ff00", azul="0000ff", blanco="ffffff", violeta="9900ff")
modes = ["fijo","fluctuacion","ciclo","stick"]

def packets(rgb, level, mode):
    if not (isinstance(rgb,str) and len(rgb)==6 and all(c in "0123456789abcdefABCDEF" for c in rgb)
            and type(level)==int and 0<=level<=100 and mode in modes):
        raise ValueError("RGB, brillo o modo incorrecto")
    return (bytes.fromhex("21 00 3e 07 a0 00 "+rgb)+bytes([level,modes.index(mode)+1]),
            bytes.fromhex("21 00 3f 03 a2 00 01"))

def load():
    try:
        s=json.loads(state.read_text())
        packets(*s)
        return s
    except (OSError,ValueError,TypeError):
        return ["ff0000",100,"fijo"]

def send(d, util, data):
    ep=util.find_descriptor(d.get_active_configuration()[(0,0)], bEndpointAddress=1)
    if ep is None or ep.bmAttributes & 3 != 3:
        raise RuntimeError("Endpoint inesperado")
    active=d.is_kernel_driver_active(0)
    if active:
        d.detach_kernel_driver(0)
    try:
        util.claim_interface(d,0)
        try:
            for p in data:
                if d.write(1,p,timeout=1000)!=len(p):
                    raise IOError("Transferencia incompleta")
                time.sleep(.003)
        finally:
            util.release_interface(d,0)
    finally:
        if active:
            d.attach_kernel_driver(0)

def apply(s):
    import usb.core, usb.util
    data=packets(*s)
    devices=list(usb.core.find(find_all=True,idVendor=0x0e6f,idProduct=0x0315))
    if len(devices)!=1:
        raise RuntimeError("Conecta un único Afterglow 0e6f:0315")
    d=devices[0]
    try:
        send(d,usb.util,data)
    finally:
        usb.util.dispose_resources(d)
    state.parent.mkdir(parents=True,exist_ok=True)
    state.write_text(json.dumps(s))
    return f"Enviado · #{s[0]} · {s[1]} % · {s[2]}"

def cli(args):
    rgb,b,m=load()
    match args:
        case [c] if c in colors: rgb,m=colors[c],"fijo"
        case [c] if c in modes: m=c
        case ["rgb",r,g,blue]: rgb,m=bytes(map(int,[r,g,blue])).hex(),"fijo"
        case ["brillo",v]: return [rgb,int(v),m]
        case ["apagar"]: return [rgb,0,"fijo"]
        case ["restaurar"]: return [rgb,b,m]
        case _: raise SystemExit("Uso: afterglow.py [rojo|verde|azul|blanco|violeta|rgb R G B|brillo 0-100|fijo|fluctuacion|ciclo|stick|apagar|restaurar]")
    return [rgb,b or 100,m]

import math, os
from PyQt6.QtCore import Qt, QTimer, QPointF, QSettings, QLockFile, QStandardPaths
from PyQt6.QtGui import (QColor, QPainter, QPainterPath, QPen, QConicalGradient,
                         QRadialGradient, QIcon, QPixmap)
from PyQt6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QSlider,
    QVBoxLayout,QHBoxLayout,QComboBox,QLineEdit,QInputDialog,QCheckBox,
    QSystemTrayIcon,QMenu,QMessageBox,QButtonGroup)

home=Path.home()
dest=home/'.local/share/afterglow-control'
desktop=home/'.local/share/applications/afterglow-control.desktop'
auto=home/'.config/autostart/afterglow-control.desktop'
def launcher(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(f"""[Desktop Entry]
Type=Application
Name=Afterglow Control
Comment=Iluminación del mando PDP
Icon={dest}/icon.png
Exec=/usr/bin/python -I "{dest}/app.py" {'--tray' if path==auto else ''}
Categories=Settings;HardwareSettings;
""")

import fcntl, struct
from PyQt6.QtGui import QLinearGradient

def axes():
    for path in Path('/sys/class/input').glob('event*'):
        try:
            ids=path/'device/id'
            if [(ids/n).read_text().strip() for n in ('vendor','product')]!=['0e6f','0315']:continue
            f=open('/dev/input/'+path.name,'rb',buffering=0)
            try:
                if struct.unpack('HHHH',fcntl.ioctl(f,0x80084502,bytes(8)))[1:3]==(0xe6f,0x315):return f
            finally:
                if sys.exc_info()[0]:f.close()
            f.close()
        except OSError:continue

def sticks(f):
    def axis(n):
        v,low,high,*_=struct.unpack('6i',fcntl.ioctl(f,0x80184540+n,bytes(24)))
        if high<=low:raise OSError()
        return max(-1,min(1,(2*v-low-high)/(high-low)))
    return [(axis(0),axis(1)),(axis(3),axis(4))]

neutral=[(0,0),(0,0)]
def gamepad(p,c,xy=neutral):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(0,-6)
    def line(color,w=1):
        p.setPen(QPen(QColor(color),w,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    def disc(x,y,r,fill,edge='#54627d',w=1):
        line(edge,w)
        p.setBrush(QColor(fill))
        p.drawEllipse(QPointF(x,y),r,r)
    for x in (-79,38):
        line('#8290a9')
        p.setBrush(QColor('#263149'))
        p.drawRoundedRect(x,-47,41,12,5,5)
    body=QPainterPath(QPointF(0,-41))
    body.cubicTo(32,-40,69,-55,85,-26)
    body.cubicTo(97,-8,118,69,96,75)
    body.cubicTo(75,84,66,33,40,33)
    body.quadTo(0,27,-40,33)
    body.cubicTo(-66,33,-75,84,-96,75)
    body.cubicTo(-118,69,-97,-8,-85,-26)
    body.cubicTo(-69,-55,-32,-40,0,-41)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for w,a in [(14,20),(6,60),(2,200)]:
        k=QColor(c)
        k.setAlpha(a)
        line(k,w)
        p.drawPath(body)
    base=QLinearGradient(0,-44,0,75)
    for t,col in [(0,'#50617a'),(.19,'#192436'),(.67,'#101728'),(1,'#34425a')]:base.setColorAt(t,QColor(col))
    p.fillPath(body,base)
    p.save()
    p.setClipPath(body)
    for side in (-1,1):
        p.save()
        p.scale(side,1)
        for i in range(6):
            line('#586e84',.7)
            p.drawPolyline([QPointF(5,-32+3*i),QPointF(27,-32+3*i),QPointF(75,16+3*i),QPointF(97,16+3*i)])
        line('#69758a')
        p.setBrush(QColor('#263144'))
        p.drawRoundedRect(69,20,20,34,6,6)
        for x in range(70,90,3):
            line('#93a4b9',1)
            p.drawLine(x,28,x,46)
        for x,y in [(38,-26),(81,12),(90,53),(10,22)]:
            disc(x,y,3,'#182437')
            line('#899cb5')
            p.drawLine(x-1,y,x+1,y)
        for x,y in [(60,-14),(84,37),(31,16)]:
            glow=QRadialGradient(x,y,54)
            k=QColor(c)
            k.setAlpha(173)
            glow.setColorAt(0,k)
            k.setAlpha(0)
            glow.setColorAt(1,k)
            p.fillRect(-10,-50,125,130,glow)
        line(c,2)
        p.drawPolyline([QPointF(6,27),QPointF(43,27),QPointF(63,35),QPointF(86,65)])
        line('#92a4bc',1)
        p.drawLine(18,-38,65,-40)
        p.restore()
    p.restore()
    for (x,y),(dx,dy) in zip([(-59,-12),(28,8)],xy):
        disc(x,y,20,'#0c1020',c,2)
        x,y=x+dx*5,y+dy*5
        disc(x,y,15,'#303a4e','#8b98a9')
        disc(x,y,12,'#101422','#536681')
        disc(x,y,9,'#171e2a','#252e3c')
    disc(-27,10,16,'#202838',c)
    for w,col in [(10,'#7b869b'),(8,'#121826')]:
        line(col,w)
        p.drawLine(-36,10,-18,10)
        p.drawLine(-27,1,-27,19)
    font=p.font()
    font.setBold(True)
    font.setPixelSize(10)
    p.setFont(font)
    for x,y,s,col in [(60,-28,'Y','#ffe25b'),(60,4,'A','#70f59c'),(44,-12,'X','#62bdff'),(76,-12,'B','#ff7583')]:
        disc(x,y,7.5,'#101727','#a1b1c6')
        line(col)
        p.drawText(x-8,y-8,16,16,Qt.AlignmentFlag.AlignCenter,s)
    for x,y in [(-16,-11),(16,-11),(0,3)]:disc(x,y,4,'#101728')
    disc(0,-26,9,'#edf5ff')
    line('#1b2437',2)
    p.drawLine(-5,-31,5,-21)
    p.drawLine(5,-31,-5,-21)
    p.restore()


en=False
def tr(es,english):return english if en else es

def stick_color(angle):
    # Clockwise from right. Fade saturation through neutral to avoid
    # adding a third saturated hue between opposite LED colours.
    sector=(angle*2/math.pi)%4
    i=int(sector)%4
    t=sector-int(sector)
    hues=(270,75,15,120,270)
    if i in (0,2):
        if i==0:
            # Keep the calibrated violet near the lower-right diagonal.
            t=t**2
        amount=abs(2*t-1)
        sat=round(255*(1-(1-amount)**3))
        return QColor.fromHsv(hues[i if t<.5 else i+1],sat,round(150+105*sat/255))
    delta=(hues[i+1]-hues[i]+180)%360-180
    return QColor.fromHsv(round(hues[i]+delta*t)%360,255,255)

def stick_light(x,y):
    # Positive Y is down. Normalize both circular and square stick limits.
    r=math.hypot(x,y)
    if r<=.12:return .5
    strength=min(1,(r-.12)/.88)
    dx,dy=x/r,y/r
    gain=.15+(.25/math.sqrt(2)-.15)*abs(2*dx*dy)
    return .5+strength*gain*(dx-dy)

CYCLE_SECONDS=6.145
# Approximate optical hue over one cycle, relative to red.
def cycle_hue(elapsed):
    points=(0,30,61,89,124,170,186,198,215,267,290,305,345,360)
    pos=(elapsed%CYCLE_SECONDS)*2
    i=int(pos)
    weight=(pos-i)/min(1.0,2*CYCLE_SECONDS-i)
    return round(points[i]+weight*(points[i+1]-points[i]))%360

class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(340,355)
        self.rgb=QColor('#ff0000')
        self.level=100
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.cycle_zero=time.monotonic()
        self.sent=None
        self.mode=0
        self.xy=neutral
        self.fd=None
        self.retry=0
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.tick)
        QApplication.instance().aboutToQuit.connect(self.release)
    def release(self):
        if self.fd:self.fd.close()
        self.fd=None
        self.xy=neutral
    def hideEvent(self,e):
        self.clock.stop()
        self.release()
    def showEvent(self,e):
        self.effect(self.mode)
    def effect(self,i):
        self.release()
        self.retry=0
        self.mode=i
        self.clock.stop()
        if i and self.isVisible():self.clock.start(40)
        self.tick()
    def tick(self):
        t=time.monotonic()
        if self.mode==3 and self.isVisible():
            if not self.fd and t>=self.retry:
                self.fd=axes()
                self.retry=t+2
            if self.fd:
                try:self.xy=sticks(self.fd)
                except OSError:self.release()
            if not self.fd:
                self.xy=[(.85*math.cos(t*2),.85*math.sin(t*2)),(.6*math.cos(t),-.6*math.sin(t))]
        self.update()
    def frame(self):
        t=time.monotonic()
        k=self.level/100
        base=self.rgb
        if self.mode==1:k*=.12+.88*(1-math.cos(t*2))*.5
        if self.mode==2:base=QColor.fromHsv(cycle_hue(t-self.cycle_zero),255,255)
        if self.mode==3:
            (x,y),(rx,ry)=self.xy
            self.direction=math.atan2(y,x) if math.hypot(x,y)>.12 else None
            if self.direction is not None:
                base=stick_color(self.direction)
            k*=stick_light(rx,ry)
        self.tone=base.hue()
        self.percent=round(100*k)
        return QColor.fromRgbF(*(v*k for v in base.getRgbF()[:3]))
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(170,177)
        g=QConicalGradient(0,0,0)
        if self.mode==3:
            for i in range(181):
                g.setColorAt(i/180,stick_color(-math.tau*i/180))
        else:
            for i in range(13): g.setColorAt(i/12,QColor.fromHsv(i*30%360,255,255))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(),160,160)
        p.setBrush(QColor('#111526'))
        p.drawEllipse(QPointF(),134,134)
        c=self.frame()
        a=math.radians(max(0,self.tone))
        p.setPen(QPen(QColor('white'),3))
        p.setBrush(c)
        if self.mode==3:
            if self.direction is not None:
                p.setBrush(stick_color(self.direction))
                p.drawEllipse(QPointF(147*math.cos(self.direction),147*math.sin(self.direction)),12,12)
        else:
            p.drawEllipse(QPointF(147*math.cos(a),-147*math.sin(a)),12,12)
        
        halo=QRadialGradient(0,0,130)
        halo.setColorAt(0,c.darker(205))
        halo.setColorAt(1,QColor(0,0,0,0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(),130,130)
        gamepad(p,c,self.xy)
        p.setPen(QColor('#f2f5ff'))
        caption=c.name().upper()
        if self.mode==3:
            match=self.sent==[self.rgb.name()[1:].lower(),self.level,'stick']
            badge='DEMO' if not self.fd else ('LIVE' if match else 'PREVIEW')
            caption+=f' · {badge}'
            p.drawText(-100,103,200,20,Qt.AlignmentFlag.AlignCenter,tr('Brillo','Brightness')+f' ≈ {self.percent}%')
        p.drawText(-100,84,200,20,Qt.AlignmentFlag.AlignCenter,caption)
    def choose(self,e):
        if self.mode==3:
            self.callback(stick_color(math.atan2(e.position().y()-177,e.position().x()-170))) if 125<math.hypot(e.position().x()-170,e.position().y()-177)<170 else None
            return
        x,y=e.position().x()-170,177-e.position().y()
        if 125<math.hypot(x,y)<170:
            self.callback(QColor.fromHsv(int(math.degrees(math.atan2(y,x)))%360,255,255))
    mousePressEvent=choose
    mouseMoveEvent=choose

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Afterglow Control")
        self.settings=QSettings("AfterglowPDP","Control")
        self.profiles=json.loads(self.settings.value("profiles","{}"))
        self.last=None
        self.power=100
        root=QVBoxLayout(self)
        root.setContentsMargins(26,22,26,22)
        root.setSpacing(16)
        def row(parent):
            r=QHBoxLayout()
            parent.addLayout(r)
            return r
        def button(layout,text,fn):
            b=QPushButton(text)
            b.clicked.connect(fn)
            layout.addWidget(b)
            return b
        top=row(root)
        self.title=QLabel()
        top.addWidget(self.title)
        top.addStretch()
        self.lang=QComboBox()
        self.lang.addItems(['Español','English'])
        self.lang.setCurrentIndex(self.settings.value('language',0,type=int))
        top.addWidget(self.lang)
        top.addSpacing(15)
        self.status=QLabel()
        top.addWidget(self.status)
        body=row(root)
        body.setSpacing(24)
        left=QVBoxLayout()
        body.addLayout(left)
        self.preview=Preview()
        self.preview.callback=self.color
        left.addWidget(self.preview)
        palette=row(left)
        for h in ["ff354d","ff872e","ffe353","3ce98d","28ccff","4863ff","c15cff","ff57b8","ffffff"]:
            b=button(palette,"",lambda _,h=h:self.color(QColor("#"+h)))
            b.setFixedSize(26,26)
            b.setToolTip("#"+h)
            b.setStyleSheet("background:#"+h+";border-radius:13px;border:0")
        right=QVBoxLayout()
        right.setSpacing(10)
        body.addLayout(right)
        right.addWidget(QLabel("COLOR  /  HEX"))
        self.hex=QLineEdit()
        self.hex.setMaxLength(7)
        self.hex.editingFinished.connect(self.edit)
        right.addWidget(self.hex)
        self.bright=QLabel()
        right.addWidget(self.bright)
        self.slider=QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0,100)
        self.slider.valueChanged.connect(self.light)
        right.addWidget(self.slider)
        self.effectLabel=QLabel()
        right.addWidget(self.effectLabel)
        group=QButtonGroup(self)
        self.group=group
        effects=row(right)
        for i,t in enumerate(["Fijo","Fluctuación","Ciclo","Stick"]):
            b=QPushButton(t)
            b.setCheckable(True)
            group.addButton(b,i)
            if i==1:b.setMinimumWidth(124)
            effects.addWidget(b)
        self.syncBtn=button(right,"",self.sync_red)
        self.syncBtn.hide()
        group.button(2).toggled.connect(self.syncBtn.setVisible)
        self.profileLabel=QLabel()
        right.addWidget(self.profileLabel)
        profiles=row(right)
        self.names=QComboBox()
        self.names.setMinimumWidth(140)
        self.names.setMaximumWidth(195)
        self.names.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.names.addItems(["Seleccionar…"]+list(self.profiles))
        self.names.activated.connect(self.select)
        profiles.addWidget(self.names,1)
        self.saveBtn=button(profiles,"Guardar",self.save)
        self.saveBtn.setMinimumWidth(94)
        self.deleteBtn=button(profiles,"Borrar",self.remove)
        right.addStretch()
        self.restore=QCheckBox("Restaurar al conectar el mando")
        self.restore.setChecked(self.settings.value("restore",False,type=bool))
        self.restore.toggled.connect(lambda v:self.settings.setValue("restore",v))
        right.addWidget(self.restore)
        self.start=QCheckBox("Iniciar en la bandeja al entrar en KDE")
        self.start.setEnabled((dest/"app.py").exists())
        self.start.setChecked(auto.exists())
        self.start.toggled.connect(lambda v:launcher(auto) if v else auto.unlink(missing_ok=True))
        right.addWidget(self.start)
        actions=row(right)
        self.off=button(actions,"Apagar",self.toggle)
        self.go=button(actions,"Aplicar al mando",lambda:self.push())
        self.go.setObjectName("primary")
        self.go.setMinimumWidth(204)
        self.off.setMinimumWidth(112)
        self.setMinimumWidth(880)
        self.notice=QLabel("Arrastra sobre el aro para elegir el tono. La vista previa muestra el color base.")
        self.notice.setWordWrap(True)
        root.addWidget(self.notice)
        group.idToggled.connect(lambda i,on:self.preview.effect(i) if on else None)
        self.setValues(load())
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        menu=QMenu(self)
        menu.addAction("Mostrar Afterglow",self.reveal)
        menu.addAction("Salir",QApplication.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason:self.reveal() if reason==QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        self.lang.currentIndexChanged.connect(self.translate)
        self.translate(self.lang.currentIndex())
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1400)
        self.poll()
    def sync_red(self):
        self.preview.cycle_zero=time.monotonic()
        self.preview.update()
        self.notice.setText(tr('Vista previa alineada al rojo.','Preview aligned to red.'))
    def translate(self,index):
        global en
        en=bool(index)
        self.settings.setValue('language',index)
        self.title.setText("<span style='color:#63edce;font-size:22pt'>◈</span>  <b style='font-size:17pt'>Afterglow</b>   CONTROL   ·   1.6")
        self.syncBtn.setText(tr("Sincronizar al rojo","Sync to red"))
        self.effectLabel.setText(tr('EFECTO','EFFECT'))
        self.profileLabel.setText(tr('PERFILES','PROFILES'))
        for i,b in enumerate(tr(['Fijo','Fluctuación','Ciclo','Stick'],['Solid','Pulse','Cycle','Stick'])):self.group.button(i).setText(b)
        self.names.setItemText(0,tr('Seleccionar…','Select…'))
        self.saveBtn.setText(tr('Guardar','Save'))
        self.deleteBtn.setText(tr('Borrar','Delete'))
        self.restore.setText(tr('Restaurar al conectar el mando','Restore when connected'))
        self.start.setText(tr('Iniciar en la bandeja al entrar en KDE','Start in tray on KDE login'))
        self.go.setText(tr('Aplicar al mando','Apply to controller'))
        self.tray.contextMenu().actions()[0].setText(tr('Mostrar Afterglow','Show Afterglow'))
        self.tray.contextMenu().actions()[1].setText(tr('Salir','Quit'))
        self.light(self.slider.value())
        self.notice.setText(tr('Vista previa orientativa. Pulsa Aplicar para enviar los cambios.','Approximate preview. Click Apply to send your changes.'))
        self.connection(self.last)
        self.preview.update()
    def connection(self,key):
        self.status.setText(tr('●  PDP conectado','●  PDP connected') if key else tr('○  Conecta un único PDP','○  Connect one PDP'))
    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
    def closeEvent(self,e):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
            e.ignore()
    def poll(self):
        import usb.core
        try:
            ds=list(usb.core.find(find_all=True,idVendor=0x0e6f,idProduct=0x0315))
        except Exception as e:
            self.notice.setText(str(e))
            ds=[]
        key=(ds[0].bus,ds[0].address) if len(ds)==1 else None
        self.connection(key)
        self.status.setStyleSheet("color:#63edce" if key else "color:#ffc775")
        for b in [self.off,self.go]: b.setEnabled(bool(key))
        if key!=self.last:
            self.preview.sent=None
            self.preview.release()
        if key and key!=self.last and self.restore.isChecked():
            QTimer.singleShot(900,lambda:self.push(load()) if self.last==key and self.restore.isChecked() else None)
        self.last=key
    def color(self,c):
        self.preview.rgb=c
        self.hex.setText(c.name().upper())
        self.preview.update()
    def edit(self):
        s=self.hex.text().strip().lstrip("#")
        c=QColor("#"+s)
        if len(s)==6 and c.isValid(): self.color(c)
        else:
            self.notice.setText(tr("Introduce seis cifras hexadecimales.","Enter six hexadecimal digits."))
            self.color(self.preview.rgb)
    def light(self,v):
        self.bright.setText(tr("INTENSIDAD","BRIGHTNESS")+f"     {v} %")
        self.preview.level=v
        self.preview.update()
        if v: self.power=v
        self.off.setText(tr("Apagar","Turn off") if v else tr("Encender","Turn on"))
    def values(self):
        return [self.preview.rgb.name()[1:],self.slider.value(),modes[self.group.checkedId()]]
    def setValues(self,s):
        self.color(QColor("#"+s[0]))
        self.slider.setValue(s[1])
        self.light(s[1])
        self.group.button(modes.index(s[2])).setChecked(True)
    def select(self,i):
        if i:self.setValues(self.profiles[self.names.itemText(i)])
    def save(self):
        name,ok=QInputDialog.getText(self,tr("Guardar perfil","Save profile"),tr("Nombre del perfil","Profile name"))
        name=name.strip()
        if not ok or not name:return
        if name in self.profiles:
            if QMessageBox.question(self,tr("Perfil","Profile"),tr("¿Sustituir el perfil?","Replace profile?"))!=QMessageBox.StandardButton.Yes:return
        else:self.names.addItem(name)
        self.profiles[name]=self.values()
        self.settings.setValue("profiles",json.dumps(self.profiles))
        self.names.setCurrentText(name)
    def remove(self):
        i=self.names.currentIndex()
        if i>0 and QMessageBox.question(self,tr("Perfil","Profile"),tr("¿Borrar el perfil seleccionado?","Delete selected profile?"))==QMessageBox.StandardButton.Yes:
            del self.profiles[self.names.currentText()]
            self.names.removeItem(i)
            self.names.setCurrentIndex(0)
            self.settings.setValue("profiles",json.dumps(self.profiles))
    def toggle(self):
        self.slider.setValue(0 if self.slider.value() else self.power)
        self.push()
    def push(self,s=None):
        try:
            v=s or self.values()
            self.preview.sent=None
            apply(v)
            if v[2]=="ciclo":self.preview.cycle_zero=time.monotonic()
            self.preview.sent=[v[0].lower(),v[1],v[2]]
            label=self.group.button(modes.index(v[2])).text()
            self.notice.setText(tr("Enviado","Sent")+f" · #{v[0]} · {v[1]} % · {label}")
        except Exception as e:self.notice.setText(tr("Error USB o de guardado · ","USB or save error · ")+str(e))

def main():
    if sys.argv[1:]==["--uninstall"]:
        for f in [desktop,auto,dest/"app.py",dest/"icon.png"]:f.unlink(missing_ok=True)
        print("Desinstalado. Se conservan los perfiles y la regla USB.")
        return
    if len(sys.argv)>1 and sys.argv[1] not in ("--install","--tray"):
        print(apply(cli(sys.argv[1:])))
        return
    global en
    app=QApplication(sys.argv)
    en=bool(QSettings("AfterglowPDP","Control").value("language",0,type=int))
    icon=QPixmap(256,256)
    icon.fill(QColor("#111526"))
    p=QPainter(icon)
    p.translate(128,115)
    gamepad(p,QColor("#63edce"))
    p.end()
    app.setWindowIcon(QIcon(icon))
    app.setDesktopFileName("afterglow-control")
    if "--install" in sys.argv:
        dest.mkdir(parents=True,exist_ok=True)
        content=Path(__file__).read_bytes()
        (dest/"app.py").write_bytes(content)
        icon.save(str(dest/"icon.png"))
        launcher(desktop)
        print("Instalado en el menú de KDE")
    lock=QLockFile(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)+"/afterglow-pdp.lock")
    if not lock.tryLock(0):
        QMessageBox.information(None,"Afterglow",tr("Ya está abierto. Usa el icono de la bandeja.","Already running. Use the tray icon."))
        return
    app.setStyle("Fusion")
    app.setStyleSheet("""
    QWidget {background:#111526;color:#e9edff;font:10pt 'DejaVu Sans'}
    QLabel {font-weight:500}
    QLineEdit,QComboBox,QPushButton,QMenu {background:#202840;border:1px solid #35405b;border-radius:8px;padding:9px}
    QPushButton:hover {border-color:#63edce}
    QPushButton:checked {background:#353166;border-color:#ad97ff}
    QPushButton#primary {background:#63edce;color:#101525;font-weight:bold}
    QPushButton:disabled,QPushButton#primary:disabled {background:#262a3b;color:#878ba1}
    QSlider::groove:horizontal {height:6px;border-radius:3px;background:#36415b}
    QSlider::sub-page:horizontal {background:#63edce;border-radius:3px}
    QSlider::handle:horizontal {background:white;width:16px;margin:-5px 0;border-radius:8px}
    QMenu::item:selected {background:#353166}
    """)
    w=Window()
    if "--tray" not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():w.show()
    app.exec()

if __name__=="__main__":main()
