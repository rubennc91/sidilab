/* Se carga con LD_PRELOAD solo en Renode cuando no se puede usar un espacio de red propio
   (unshare bloqueado, por ejemplo en Docker): cualquier socket que Renode abra para escuchar
   queda en la interfaz local. Su servidor GDB escucha en 0.0.0.0 y no deja elegir la dirección. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <netinet/in.h>
#include <string.h>
#include <sys/socket.h>

int bind(int fd, const struct sockaddr *a, socklen_t n) {
    static int (*real)(int, const struct sockaddr *, socklen_t);
    if (!real) real = (int (*)(int, const struct sockaddr *, socklen_t))dlsym(RTLD_NEXT, "bind");
    if (a && a->sa_family == AF_INET && n >= sizeof(struct sockaddr_in)) {
        struct sockaddr_in s;
        memcpy(&s, a, sizeof s);
        s.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        return real(fd, (const struct sockaddr *)&s, sizeof s);
    }
    if (a && a->sa_family == AF_INET6 && n >= sizeof(struct sockaddr_in6)) {
        /* ::ffff:127.0.0.1 en un socket de doble pila: solo acepta 127.0.0.1. Si el socket es solo
           IPv6, el núcleo rechaza esa dirección y Renode no escucha: nunca queda abierto fuera. */
        struct sockaddr_in6 s;
        memcpy(&s, a, sizeof s);
        memset(&s.sin6_addr, 0, sizeof s.sin6_addr);
        s.sin6_addr.s6_addr[10] = s.sin6_addr.s6_addr[11] = 0xff;
        s.sin6_addr.s6_addr[12] = 127;
        s.sin6_addr.s6_addr[15] = 1;
        return real(fd, (const struct sockaddr *)&s, sizeof s);
    }
    return real(fd, a, n);
}
