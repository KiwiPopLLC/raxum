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
            resp = http.client.HTTPResponse(sock)
            resp.begin()
            assert resp.status == status, (target, resp.status)
            assert resp.getheader("Connection") == "close"
            if status == 405:
                assert resp.getheader("Allow") == "GET"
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
