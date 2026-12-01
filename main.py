import asyncio
import socket
import threading
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.clock import Clock

HOST = '127.0.0.1'
PORT = 8888
FRAGMENT_SIZE = 2
SPLIT_LIMIT = 80
DELAY_SEC = 0.002

TARGET_DOMAINS = (
    'youtube.com', 'googlevideo.com', 'ytimg.com',
    'ggpht.com', 'youtu.be', 'googleapis.com'
)

class DPIProxyApp(App):
    def build(self):
        self.running = False
        self.loop = None
        self.server = None

        layout = BoxLayout(orientation='vertical', padding=30, spacing=20)
        self.status_lbl = Label(
            text='ПРОКСИ ОСТАНОВЛЕН\n127.0.0.1:8888',
            halign='center',
            font_size='20sp'
        )
        self.log_lbl = Label(
            text='Нажми ЗАПУСТИТЬ и пропиши 127.0.0.1:8888\nв настройках прокси Wi-Fi.',
            halign='center',
            font_size='14sp',
            color=(0.7, 0.7, 0.7, 1)
        )
        self.btn = Button(
            text='ЗАПУСТИТЬ',
            font_size='22sp',
            size_hint=(1, 0.35),
            background_color=(0.1, 0.6, 0.3, 1)
        )
        self.btn.bind(on_press=self.toggle_proxy)

        layout.add_widget(self.status_lbl)
        layout.add_widget(self.log_lbl)
        layout.add_widget(self.btn)
        return layout

    def update_log(self, msg):
        Clock.schedule_once(lambda dt: setattr(self.log_lbl, 'text', msg))

    def toggle_proxy(self, instance):
        if not self.running:
            self.running = True
            self.btn.text = 'ОСТАНОВИТЬ'
            self.btn.background_color = (0.7, 0.15, 0.15, 1)
            self.status_lbl.text = f'РАБОТАЕТ\n{HOST}:{PORT}'
            threading.Thread(target=self.run_server_thread, daemon=True).start()
        else:
            self.running = False
            self.btn.text = 'ЗАПУСТИТЬ'
            self.btn.background_color = (0.1, 0.6, 0.3, 1)
            self.status_lbl.text = 'ПРОКСИ ОСТАНОВЛЕН'
            if self.loop and self.server:
                self.loop.call_soon_threadsafe(self.server.close)
                    def run_server_thread(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self.start_proxy())
        except Exception as e:
            self.update_log(f'Ошибка: {e}')

    async def pipe(self, reader, writer, frag=False):
        first = True
        try:
            while self.running:
                data = await reader.read(16384)
                if not data:
                    break
                if frag and first and len(data) > FRAGMENT_SIZE:
                    first = False
                    limit = min(len(data), SPLIT_LIMIT)
                    for i in range(0, limit, FRAGMENT_SIZE):
                        writer.write(data[i:i + FRAGMENT_SIZE])
                        await writer.drain()
                        await asyncio.sleep(DELAY_SEC)
                    if limit < len(data):
                        writer.write(data[limit:])
                        await writer.drain()
                else:
                    first = False
                    writer.write(data)
                    await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def handle_client(self, local_reader, local_writer):
        try:
            req = await local_reader.readline()
            parts = req.decode('utf-8', errors='ignore').split()
            if len(parts) < 2:
                local_writer.close()
                return
            method = parts[0]
            target = parts[1]
            while True:
                line = await local_reader.readline()
                if not line or line == b'\r\n':
                    break
            if method == 'CONNECT':
                host, port = target.rsplit(':', 1) if ':' in target else (target, 443)
                r_reader, r_writer = await asyncio.open_connection(host, int(port))
                sock = r_writer.get_extra_info('socket')
                if sock:
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                local_writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                await local_writer.drain()
                is_yt = any(host.endswith(d) for d in TARGET_DOMAINS)
                if is_yt:
                    self.update_log(f'Обход DPI: {host}')
                await asyncio.gather(
                    self.pipe(local_reader, r_writer, frag=is_yt),
                    self.pipe(r_reader, local_writer, frag=False)
                )
            else:
                local_writer.close()
        except Exception:
            try:
                local_writer.close()
            except Exception:
                pass

    async def start_proxy(self):
        self.server = await asyncio.start_server(self.handle_client, HOST, PORT)
        async with self.server:
            await self.server.serve_forever()

if __name__ == '__main__':
    DPIProxyApp().run()
    