import socket, threading, time, sys
def count(port):
    n=0
    for line in open('/proc/net/tcp').read().splitlines()[1:]:
        p=line.split()
        if p[3]=='06' and int(p[2].split(':')[1],16)==port: n+=1
    return n
port=9555
ls=socket.socket(); ls.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); ls.bind(('127.0.0.1',port)); ls.listen(512)
def srv():
    while True:
        c,_=ls.accept()
        while c.recv(10): pass          # wait for the client's FIN, so the client closes first
        c.close()
threading.Thread(target=srv,daemon=True).start()
for i in range(300):
    s=socket.create_connection(('127.0.0.1',port)); s.send(b'x'); time.sleep(0.002); s.close()
fin=open('/proc/sys/net/ipv4/tcp_fin_timeout').read().strip()
t0=time.time(); out=[]
while time.time()-t0<75:
    out.append((round(time.time()-t0),count(port))); time.sleep(5)
print('tcp_fin_timeout',fin, out)
