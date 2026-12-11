#!/usr/bin/python3
import gi, psutil, time, os, math, subprocess, configparser
from pathlib import Path
from collections import deque
gi.require_version('Gtk','4.0')
gi.require_version('Adw','1')
from gi.repository import Gtk, Adw, GLib
class Monitor(Adw.Application):
    def __init__(self):
        super().__init__(application_id='org.lucasos.TaskManager')
        self.history={k:deque([0]*60,maxlen=60) for k in ('CPU','Memória','Disco','Rede','GPU','Upload')}
        self.current='CPU'
        self.cores=[deque([0]*60,maxlen=60) for _ in range(psutil.cpu_count() or 1)]
        self.mini={}
        self.per_core=True
        self.last=time.monotonic()
        self.net=psutil.net_io_counters(pernic=True)
        self.disk=psutil.disk_io_counters()
        self.unit='Mbps'
        self.iface=None
        self.processes={}
    def do_activate(self):
        if self.get_active_window():
            self.get_active_window().present(); return
        self.win=Adw.ApplicationWindow(application=self,title='Gerenciador de Tarefas',default_width=1000,default_height=650)
        root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.append(Adw.HeaderBar())
        self.stack=Gtk.Stack()
        switch=Gtk.StackSidebar(stack=self.stack)
        body=Gtk.Box(); body.append(switch); body.append(self.stack); self.stack.set_hexpand(True)
        root.append(body); body.set_vexpand(True)
        perf=Gtk.Box(spacing=16); perf.set_margin_top(16); perf.set_margin_bottom(16); perf.set_margin_start(16); perf.set_margin_end(16)
        left=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8); perf.append(left)
        self.buttons={}
        for name in ('CPU','Memória','Disco','Rede','GPU'):
            b=Gtk.Button(label=name); b.set_size_request(150,60); b.connect('clicked',self.select,name); left.append(b); self.buttons[name]=b
            mini=Gtk.DrawingArea(); mini.set_content_height(35); mini.set_draw_func(self.draw_mini,name); left.append(mini); self.mini[name]=mini
        right=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12); right.set_hexpand(True); perf.append(right)
        self.title=Gtk.Label(label='CPU',xalign=0); self.title.add_css_class('title-1'); right.append(self.title)
        self.interfaces=Gtk.DropDown.new_from_strings(list(self.net) or ['—'])
        self.interfaces.connect('notify::selected',self.change_iface); right.append(self.interfaces)
        self.units=Gtk.DropDown.new_from_strings(['Mbps','MB/s']); self.units.connect('notify::selected',self.change_unit); right.append(self.units)
        self.core_toggle=Gtk.CheckButton(label='Gráficos por processador lógico',active=True); self.core_toggle.connect('toggled',self.toggle_cores); right.append(self.core_toggle)
        self.graph=Gtk.DrawingArea(); self.graph.set_content_height(230); self.graph.set_draw_func(self.draw); right.append(self.graph)
        right.append(Gtk.Label(label='Últimos 60 segundos'))
        self.detail=Gtk.Label(xalign=0,wrap=True); right.append(self.detail)
        self.stack.add_titled(perf,'performance','Desempenho')
        proc=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        self.search=Gtk.SearchEntry(placeholder_text='Pesquisar processos'); proc.append(self.search)
        scroll=Gtk.ScrolledWindow(vexpand=True); self.list=Gtk.ListBox(); scroll.set_child(self.list); proc.append(scroll)
        self.stack.add_titled(proc,'processes','Processos')
        self.extra={}
        for key,title in [('startup','Inicialização'),('users','Usuários'),('details','Detalhes'),('services','Serviços')]:
            panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
            refresh=Gtk.Button(label='Atualizar'); refresh.connect('clicked',lambda b,k=key:self.refresh_extra(k)); panel.append(refresh)
            sc=Gtk.ScrolledWindow(vexpand=True); listing=Gtk.ListBox(); sc.set_child(listing); panel.append(sc)
            self.extra[key]=listing; self.stack.add_titled(panel,key,title)
        settings=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        settings.set_margin_start(16); settings.set_margin_top(16)
        settings.append(Gtk.Label(label='Tema',xalign=0))
        theme=Gtk.DropDown.new_from_strings(['Sistema','Claro','Escuro'])
        theme.connect('notify::selected',lambda w,p:Adw.StyleManager.get_default().set_color_scheme([Adw.ColorScheme.DEFAULT,Adw.ColorScheme.FORCE_LIGHT,Adw.ColorScheme.FORCE_DARK][w.get_selected()]))
        settings.append(theme)
        settings.append(Gtk.Label(label='Unidade de rede',xalign=0))
        units=Gtk.DropDown.new_from_strings(['Mbps','MB/s'])
        units.connect('notify::selected',lambda w,p:self.units.set_selected(w.get_selected()))
        self.units.connect('notify::selected',lambda w,p:units.set_selected(w.get_selected()))
        settings.append(units)
        settings.append(Gtk.Label(label='Atualização: 1 segundo • Histórico: 60 segundos',xalign=0))
        self.stack.add_titled(settings,'settings','Configurações')
        self.stack.connect('notify::visible-child-name',lambda *a:self.refresh_extra(self.stack.get_visible_child_name()))
        self.status=Gtk.Label(); root.append(self.status)
        self.win.set_content(root); self.win.present()
        self.change_iface(); self.select(None,'CPU'); self.tick(); GLib.timeout_add_seconds(1,self.tick)
    def refresh_extra(self,key):
        if key not in self.extra: return
        listing=self.extra[key]
        while listing.get_first_child(): listing.remove(listing.get_first_child())
        def add(value):
            label=Gtk.Label(label=value,xalign=0,wrap=True,selectable=True)
            label.set_margin_top(6); label.set_margin_bottom(6); listing.append(label)
        if key=='startup':
            entries={}
            for directory in [Path('/etc/xdg/autostart'),Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'autostart']:
                for path in directory.glob('*.desktop'): entries[path.name]=path
            for name,path in sorted(entries.items()):
                try:
                    c=configparser.ConfigParser(interpolation=None,strict=False); c.read(path,encoding='utf-8')
                    d=c['Desktop Entry']; hidden=d.get('Hidden','false').lower()=='true' or d.get('X-GNOME-Autostart-enabled','true').lower()=='false'
                    add(d.get('Name',name)+' | '+('Desativado' if hidden else 'Configurado')+' | '+str(path))
                except (OSError,ValueError,KeyError,configparser.Error): continue
        elif key=='users':
            totals={}
            for p in psutil.process_iter(['username','memory_info','cpu_percent']):
                try:
                    d=p.info; u=d['username'] or 'Desconhecido'; t=totals.setdefault(u,[0,0,0]); t[0]+=1; t[1]+=d['memory_info'].rss if d['memory_info'] else 0; t[2]+=d['cpu_percent'] or 0
                except (psutil.Error,TypeError): continue
            sessions={u.name for u in psutil.users()}
            for u,t in sorted(totals.items()): add(f'{u} | {t[0]} processos | RSS somado {t[1]/2**20:.1f} MiB | CPU {t[2]:.1f}%'+(' | Sessão ativa' if u in sessions else ''))
        elif key=='details':
            for p in psutil.process_iter(['pid','name','username','status','nice','memory_info','cpu_percent']):
                try:
                    d=p.info; m=d['memory_info'].rss/2**20 if d['memory_info'] else 0
                    add(f"{d['pid']} | {d['name']} | {d['username']} | {d['status']} | nice {d['nice']} | CPU {d['cpu_percent'] or 0:.1f}% | RAM {m:.1f} MiB")
                except (psutil.Error,TypeError): continue
        elif key=='services':
            for scope,args in [('Sistema',[]),('Usuário',['--user'])]:
                try:
                    result=subprocess.run(['systemctl',*args,'list-units','--type=service','--all','--no-pager','--no-legend','--plain'],capture_output=True,text=True,timeout=3)
                    if result.returncode: add(scope+' | indisponível')
                    else:
                        for line in result.stdout.splitlines(): add(scope+' | '+line.strip())
                except (OSError,subprocess.TimeoutExpired): add(scope+' | indisponível')
        if not listing.get_first_child(): add('Nenhum registro disponível.')
    def change_iface(self,*args):
        item=self.interfaces.get_selected_item()
        self.iface=item.get_string() if item else None
        for k in ('Rede','Upload'): self.history[k]=deque([0]*60,maxlen=60)
    def change_unit(self,*args):
        self.unit='Mbps' if self.units.get_selected()==0 else 'MB/s'
    def select(self,button,name):
        self.current=name; self.title.set_label(name)
        self.core_toggle.set_visible(name=='CPU')
        self.interfaces.set_visible(name=='Rede'); self.units.set_visible(name=='Rede')
        self.graph.queue_draw()
    def toggle_cores(self,button):
        self.per_core=button.get_active(); self.graph.queue_draw()
    def draw_mini(self,area,cr,w,h,name):
        keys=[name]+(['Upload'] if name=='Rede' else [])
        scale=max(1,max(max(self.history[k]) for k in keys)) if name in ('Rede','Disco') else 100
        self.plot(cr,0,0,w,h,[self.history[k] for k in keys],scale)
    def plot(self,cr,x,y,w,h,series,scale):
        cr.save(); cr.translate(x,y); cr.rectangle(0,0,w,h); cr.clip()
        cr.set_source_rgba(.5,.5,.5,.22); cr.set_line_width(1)
        for i in range(11):
            cr.move_to(i*w/10,0); cr.line_to(i*w/10,h)
            cr.move_to(0,i*h/10); cr.line_to(w,i*h/10)
        cr.stroke()
        for n,values in enumerate(series):
            cr.set_source_rgb(*((.25,.75,.48) if len(series)>1 and n==0 else (.35,.6,.95)))
            cr.set_line_width(1.5)
            for i,v in enumerate(values):
                px=i*w/59; py=h-min(1,max(0,v)/scale)*h
                if i==0: cr.move_to(px,py)
                else: cr.line_to(px,py)
            cr.stroke()
        cr.restore()
    def draw(self,area,cr,w,h):
        if self.current=='CPU' and self.per_core:
            count=len(self.cores); cols=math.ceil(math.sqrt(count)); rows=math.ceil(count/cols)
            cw=w/cols; ch=h/rows
            for i,values in enumerate(self.cores):
                x=(i%cols)*cw; y=(i//cols)*ch
                self.plot(cr,x+2,y+15,max(1,cw-4),max(1,ch-17),[values],100)
                cr.set_source_rgb(.5,.5,.5); cr.set_font_size(10); cr.move_to(x+4,y+11); cr.show_text('CPU '+str(i))
            return
        cr.set_source_rgba(.5,.5,.5,.25); cr.set_line_width(1)
        for i in range(11):
            cr.move_to(i*w/10,0); cr.line_to(i*w/10,h); cr.move_to(0,i*h/10); cr.line_to(w,i*h/10)
        cr.stroke()
        keys=[self.current]+(['Upload'] if self.current=='Rede' else [])
        scale=max(1,max(max(self.history[k]) for k in keys)) if self.current in ('Rede','Disco') else 100
        for k in keys:
            cr.set_source_rgb(*((.25,.75,.48) if k=='Rede' else (.35,.6,.95)))
            cr.set_line_width(2)
            for i,v in enumerate(self.history[k]):
                x=i*w/59; y=h-min(1,v/scale)*h
                if i==0: cr.move_to(x,y)
                else: cr.line_to(x,y)
            cr.stroke()
    def temperatures(self):
        import glob
        groups={k:[] for k in ('CPU','GPU','Memória','Disco')}
        for path in sorted(glob.glob('/sys/class/hwmon/hwmon*')):
            base=Path(path)
            try: driver=(base/'name').read_text().strip()
            except OSError: continue
            device=os.path.realpath(base/'device')
            if driver in ('coretemp','k10temp','zenpower','cpu_thermal','k8temp'): group='CPU'
            elif driver in ('amdgpu','nouveau','i915','xe','nvidia') or '/drm/' in device: group='GPU'
            elif driver in ('jc42','spd5118','ts5111','dimmtemp'): group='Memória'
            elif driver in ('nvme','drivetemp'): group='Disco'
            else: continue
            for sensor in sorted(base.glob('temp*_input')):
                try:
                    value=float(sensor.read_text().strip())/1000
                    if not math.isfinite(value) or not -50<=value<=200: continue
                    labelpath=base/(sensor.name.replace('_input','_label'))
                    try: label=labelpath.read_text().strip()
                    except OSError: label=sensor.name.replace('_input','')
                    identity=Path(device).name if device else base.name
                    groups[group].append(f'{driver} ({identity}) — {label}: {value:.1f} °C')
                except (OSError,ValueError): continue
        return groups
    def tick(self):
        now=time.monotonic(); dt=max(.001,now-self.last); self.last=now
        for history,value in zip(self.cores,psutil.cpu_percent(percpu=True)): history.append(value)
        cpu=psutil.cpu_percent(); mem=psutil.virtual_memory(); swap=psutil.swap_memory()
        net=psutil.net_io_counters(pernic=True); a=net.get(self.iface); b=self.net.get(self.iface)
        rx=max(0,a.bytes_recv-b.bytes_recv)*8/dt/1e6 if a and b else 0
        tx=max(0,a.bytes_sent-b.bytes_sent)*8/dt/1e6 if a and b else 0
        self.net=net
        disk=psutil.disk_io_counters(); rd=max(0,disk.read_bytes-self.disk.read_bytes)/dt/1e6 if disk and self.disk else 0; wr=max(0,disk.write_bytes-self.disk.write_bytes)/dt/1e6 if disk and self.disk else 0; self.disk=disk
        gpu=None
        import glob
        for p in glob.glob('/sys/class/drm/card*/device/gpu_busy_percent'):
            try:
                with open(p) as f: gpu=float(f.read())
                break
            except (OSError,ValueError): pass
        for k,v in [('CPU',cpu),('Memória',mem.percent),('Disco',rd+wr),('Rede',rx),('Upload',tx),('GPU',gpu or 0)]: self.history[k].append(v)
        factor=1 if self.unit=='Mbps' else 8
        rate=lambda v:f'{v/factor:.2f} {self.unit}'
        labels={'CPU':f'{cpu:.1f}%','Memória':f'{mem.percent:.1f}%','Disco':f'{rd+wr:.2f} MB/s','Rede':f'↓ {rate(rx)}\n↑ {rate(tx)}','GPU':f'{gpu:.1f}%' if gpu is not None else 'Indisponível'}
        for k,v in labels.items(): self.buttons[k].set_label(k+'\n'+v)
        details={'CPU':f'Utilização: {cpu:.1f}%\nNúcleos lógicos: {psutil.cpu_count()}','Memória':f'Em uso: {mem.used/2**30:.2f} GiB\nTotal: {mem.total/2**30:.2f} GiB\nDisponível: {mem.available/2**30:.2f} GiB\nSwap: {swap.used/2**30:.2f} GiB','Disco':f'Leitura: {rd:.2f} MB/s\nGravação: {wr:.2f} MB/s','Rede':f'Recebimento: {rate(rx)}\nEnvio: {rate(tx)}\nTotal recebido: {a.bytes_recv/1e9:.3f} GB\nTotal enviado: {a.bytes_sent/1e9:.3f} GB' if a else 'Interface indisponível','GPU':labels['GPU']}
        freq=psutil.cpu_freq()
        details['CPU']+=f'\nNúcleos físicos: {psutil.cpu_count(logical=False) or "—"}\nProcessos: {len(psutil.pids())}\nTempo de atividade: {int(time.time()-psutil.boot_time())//3600} h {int(time.time()-psutil.boot_time())%3600//60} min'
        if freq: details['CPU']+=f'\nFrequência atual: {freq.current/1000:.2f} GHz\nFrequência máxima: {freq.max/1000:.2f} GHz' if freq.max else f'\nFrequência atual: {freq.current/1000:.2f} GHz'
        for mini in self.mini.values(): mini.queue_draw()
        temps=self.temperatures()
        if self.current in temps:
            readings=temps[self.current]
            details[self.current]+='\n\nTemperaturas\n'+('\n'.join(readings) if readings else 'Não disponível — sensor não exposto pelo driver')
        self.detail.set_label(details[self.current]); self.graph.queue_draw(); self.status.set_label(f'CPU: {cpu:.1f}%  |  RAM: {mem.percent:.1f}%')
        if self.stack.get_visible_child_name()=='processes':
            while self.list.get_first_child(): self.list.remove(self.list.get_first_child())
            rows=[]; q=self.search.get_text().lower()
            for p in psutil.process_iter(['pid','name','cpu_percent','memory_info']):
                try:
                    d=p.info
                    if q in (d['name'] or '').lower(): rows.append((d['cpu_percent'] or 0,d['pid'],d['name'],d['memory_info'].rss/2**20 if d['memory_info'] else 0))
                except (psutil.Error,TypeError): pass
            for c,pid,n,m in sorted(rows,reverse=True)[:200]:
                self.list.append(Gtk.Label(label=f'{n}  |  PID {pid}  |  CPU {c:.1f}%  |  RAM {m:.1f} MiB',xalign=0))
        return True
Monitor().run()
