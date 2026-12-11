#!/usr/bin/python3
import gi, psutil, time, os, math
from collections import deque
gi.require_version('Gtk','4.0')
gi.require_version('Adw','1')
from gi.repository import Gtk, Adw, GLib
class Monitor(Adw.Application):
    def __init__(self):
        super().__init__(application_id='org.lucasos.TaskManager')
        self.history={k:deque([0]*60,maxlen=60) for k in ('CPU','Memória','Disco','Rede','GPU','Upload')}
        self.current='CPU'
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
        right=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12); right.set_hexpand(True); perf.append(right)
        self.title=Gtk.Label(label='CPU',xalign=0); self.title.add_css_class('title-1'); right.append(self.title)
        self.interfaces=Gtk.DropDown.new_from_strings(list(self.net) or ['—'])
        self.interfaces.connect('notify::selected',self.change_iface); right.append(self.interfaces)
        self.units=Gtk.DropDown.new_from_strings(['Mbps','MB/s']); self.units.connect('notify::selected',self.change_unit); right.append(self.units)
        self.graph=Gtk.DrawingArea(); self.graph.set_content_height(230); self.graph.set_draw_func(self.draw); right.append(self.graph)
        right.append(Gtk.Label(label='Últimos 60 segundos'))
        self.detail=Gtk.Label(xalign=0,wrap=True); right.append(self.detail)
        self.stack.add_titled(perf,'performance','Desempenho')
        proc=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        self.search=Gtk.SearchEntry(placeholder_text='Pesquisar processos'); proc.append(self.search)
        scroll=Gtk.ScrolledWindow(vexpand=True); self.list=Gtk.ListBox(); scroll.set_child(self.list); proc.append(scroll)
        self.stack.add_titled(proc,'processes','Processos')
        self.status=Gtk.Label(); root.append(self.status)
        self.win.set_content(root); self.win.present()
        self.change_iface(); self.select(None,'CPU'); self.tick(); GLib.timeout_add_seconds(1,self.tick)
    def change_iface(self,*args):
        item=self.interfaces.get_selected_item()
        self.iface=item.get_string() if item else None
        for k in ('Rede','Upload'): self.history[k]=deque([0]*60,maxlen=60)
    def change_unit(self,*args):
        self.unit='Mbps' if self.units.get_selected()==0 else 'MB/s'
    def select(self,button,name):
        self.current=name; self.title.set_label(name)
        self.interfaces.set_visible(name=='Rede'); self.units.set_visible(name=='Rede')
        self.graph.queue_draw()
    def draw(self,area,cr,w,h):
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
    def tick(self):
        now=time.monotonic(); dt=max(.001,now-self.last); self.last=now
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
