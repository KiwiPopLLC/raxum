"""Start the compiled loopback application and check HTTP responses."""
import http.client
import json
import select
import socket
import subprocess
import sys


def check(server):
    if not select.select([server.stdout], [], [], 8)[0]:
        raise TimeoutError("no listening port")
    port = int(server.stdout.readline())

    def request(method, target, status, message=None):
        with socket.create_connection(("127.0.0.1", port), timeout=4) as sock:
            sock.sendall(f"{method} {target} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
            resp = http.client.HTTPResponse(sock, method=method)
            resp.begin()
            assert resp.status == status, (target, resp.status)
            assert resp.getheader("Connection") == "close"
            if status == 405:
                assert resp.getheader("Allow") == "GET, HEAD"
            data = resp.read()
            assert int(resp.getheader("Content-Length")) == len(data)
            if message is not None:
                assert resp.getheader("Content-Type") == "application/json"
                assert json.loads(data) == {"message": message}

    with socket.create_connection(("127.0.0.1", port), timeout=4) as slow:
        slow.sendall(b"GET /hello/Ki")
        request("GET", "/hello/Lychee", 200, "Hello, Lychee!")
        slow.sendall(b"wi HTTP/1.1\r\nHost: localhost\r\n\r\n")
        reply = http.client.HTTPResponse(slow)
        reply.begin()
        assert json.loads(reply.read()) == {"message": "Hello, Kiwi!"}
    request("GET", "/hello/%22%5C%20%F0%9F%90%B6?x=y", 200, 'Hello, "\\ 🐶!')
    request("GET", "/hello/", 404)
    request("GET", "/hello/a/b", 404)
    request("GET", "/other", 404)
    request("POST", "/hello/Jason", 405)
    request("POST", "/other", 404)
    request("GET", "/hello/%Q4", 400)
    request("GET", "/hello/%ff", 400)
    request("GET", "/hello/" + "a" * 129, 431)
    request("GET", "/hello/" + "a" * 4200, 431)
    request("GET", "/hello?name=Kiwi+%26+Lychee", 200, "Hello, Kiwi & Lychee!")
    request("GET", "/hello?name=%xy", 400)
    request("GET", "/hello/ki%2Fwi", 200, "Hello, ki/wi!")

    def raw(parts, status, expected=b"", **headers):
        with socket.create_connection(("127.0.0.1", port), timeout=4) as sock:
            for part in parts:
                sock.sendall(part)
            sock.shutdown(socket.SHUT_WR)
            data = bytearray()
            while chunk := sock.recv(2048):
                data.extend(chunk)
        head, body = bytes(data).split(b"\r\n\r\n", 1)
        assert head.startswith(f"HTTP/1.1 {status} ".encode()), head
        assert body == expected, (body, expected)
        for key, value in headers.items():
            assert f"{key.replace('_', '-')}: {value}".encode() in head.split(b"\r\n"), head

    raw([b"HEAD /hello/Kiwi HTTP/1.1\r\nHost: localhost\r\n\r\n"], 200,
        Content_Length=len(b'{"message":"Hello, Kiwi!"}'))
    raw([b"GET /redirect HTTP/1.0\r\n\r\n"], 307, Location="/hello/world")
    raw([b"GET /header HTTP/1.1\r\nHost: app\r\nX-Label:  yes \t\r\n\r\n"], 200, b"yes")
    raw([b"DELETE /hello HTTP/1.0\r\n\r\n"], 405, Allow="GET, HEAD, POST")
    prefix = b"POST /body HTTP/1.1\r\nHost: localhost\r\n"
    raw([prefix, b"Content-Length: 5\r\n\r\na", b"b\x00cd"], 201, b"ab\x00cd", X_Mode="echo")
    raw([prefix, b"Content-Length: 6\r\n\r\nshort"], 400)
    for line in (b"Content-Length: -1", b"Content-Length: 2\r\nContent-Length: 2",
                 b"Content-Length: 1\r\nTransfer-Encoding: chunked",
                 b"Transfer-Encoding: chunked", b"Host: twice", b"x : value", b"fold: start\r\n rest"):
        raw([prefix + line + b"\r\n\r\n"], 400)
    raw([prefix + b"Expect: 100-continue\r\n\r\n"], 417)
    raw([prefix + b"Content-Length: 4097\r\n\r\n"], 413)
    form = b"POST /hello HTTP/1.1\r\nHost: app\r\nContent-Length: 12\r\n"
    raw([form + b"\r\nname=A%26B+C"], 415)
    raw([form + b"Content-Type: application/x-www-form-urlencoded; charset=utf-8\r\n\r\n",
         b"name=A%26B+C"], 200, b'{"message":"Hello, A&B C!"}')
    print("PASS headers, query, forms, binary POST, HEAD, redirect and invalid framing")
    print("PASS interleaved GETs, escaping, Unicode, 400, 404, 405 with Allow, and bounds")


if __name__ == "__main__":
    with subprocess.Popen(sys.argv[1:], stdout=subprocess.PIPE) as server:
        try:
            check(server)
        finally:
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()
