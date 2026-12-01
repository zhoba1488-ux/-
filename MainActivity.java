package com.custom.dpibypass;

import android.os.Bundle;
import android.webkit.JavascriptInterface;
import com.getcapacitor.BridgeActivity;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;

public class MainActivity extends BridgeActivity {
    private ServerSocket serverSocket;
    private volatile boolean running = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getBridge().getWebView().addJavascriptInterface(new Object() {
            @JavascriptInterface
            public void startProxy() {
                if (running) return;
                running = true;
                new Thread(() -> runProxy()).start();
            }

            @JavascriptInterface
            public void stopProxy() {
                running = false;
                try { if (serverSocket != null) serverSocket.close(); } catch (Exception ignored) {}
            }
        }, "DPIBridge");
    }

    private void runProxy() {
        try {
            serverSocket = new ServerSocket();
            serverSocket.setReuseAddress(true);
            serverSocket.bind(new InetSocketAddress("127.0.0.1", 8888));
            while (running) {
                Socket client = serverSocket.accept();
                new Thread(() -> handleClient(client)).start();
            }
        } catch (Exception ignored) {}
    }

    private void handleClient(Socket client) {
        try {
            InputStream in = client.getInputStream();
            OutputStream out = client.getOutputStream();
            StringBuilder header = new StringBuilder();
            int b;
            while ((b = in.read()) != -1) {
                header.append((char) b);
                if (header.toString().endsWith("\r\n\r\n")) break;
            }
            String[] lines = header.toString().split("\r\n");
            if (lines.length == 0 || !lines.startsWith("CONNECT ")) { client.close(); return; }

            String target = lines.split(" ");
            String[] hp = target.split(":");
            String host = hp;
            int port = hp.length > 1 ? Integer.parseInt(hp) : 443;

            Socket remote = new Socket();
            remote.setTcpNoDelay(true);
            remote.connect(new InetSocketAddress(host, port), 5000);

            out.write("HTTP/1.1 200 Connection Established\r\n\r\n".getBytes());
            out.flush();

            boolean isTarget = host.endsWith("youtube.com") || host.endsWith("googlevideo.com") || host.endsWith("ytimg.com") || host.endsWith("youtu.be") || host.endsWith("ggpht.com");

            Thread t1 = new Thread(() -> pipe(in, getOut(remote), isTarget));
            Thread t2 = new Thread(() -> pipe(getIn(remote), out, false));
            t1.start(); t2.start();
            t1.join(); t2.join();
            remote.close(); client.close();
        } catch (Exception e) {
            try { client.close(); } catch (Exception ignored) {}
        }
    }

    private InputStream getIn(Socket s) { try { return s.getInputStream(); } catch (Exception e) { return null; } }
    private OutputStream getOut(Socket s) { try { return s.getOutputStream(); } catch (Exception e) { return null; } }

    private void pipe(InputStream in, OutputStream out, boolean frag) {
        if (in == null || out == null) return;
        byte[] buf = new byte;
        boolean first = true;
        try {
            int n;
            while ((n = in.read(buf)) != -1) {
                if (frag && first && n > 5) {
                    first = false;
                    // Режем TLS Record Header (первые 5 байт отдельно) + по 1 байту область SNI
                    out.write(buf, 0, 5);
                    out.flush();
                    Thread.sleep(3);

                    int limit = Math.min(n, 160);
                    for (int i = 5; i < limit; i++) {
                        out.write(buf, i, 1);
                        out.flush();
                        Thread.sleep(2);
                    }
                    if (limit < n) {
                        out.write(buf, limit, n - limit);
                        out.flush();
                    }
                } else {
                    first = false;
                    out.write(buf, 0, n);
                    out.flush();
                }
            }
        } catch (Exception ignored) {}
    }
}
