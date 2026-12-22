// goclient makes one TLS connection with Go's standard library and reports what happens.
package main

import (
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"os"
	"runtime"
)

func main() {
	addr, name, caFile := os.Args[1], os.Args[2], os.Args[3]
	pem, err := os.ReadFile(caFile)
	if err != nil {
		panic(err)
	}
	pool := x509.NewCertPool()
	fmt.Println("go:", runtime.Version(), "| CA certificate added to pool:", pool.AppendCertsFromPEM(pem))

	c, err := tls.Dial("tcp", addr, &tls.Config{ServerName: name, RootCAs: pool})
	if err == nil {
		fmt.Println("verified: yes")
		c.Close()
		return
	}
	fmt.Println("verified: no:", err)

	// Does the handshake itself work when certificate checking is off?
	c, err2 := tls.Dial("tcp", addr, &tls.Config{ServerName: name, InsecureSkipVerify: true})
	if err2 != nil {
		fmt.Println("handshake without verification: no:", err2)
	} else {
		cs := c.ConnectionState()
		fmt.Printf("handshake without verification: ok, issuer=%q sigalg=%v key=%v\n",
			cs.PeerCertificates[0].Issuer, cs.PeerCertificates[0].SignatureAlgorithm, cs.PeerCertificates[0].PublicKeyAlgorithm)
		c.Close()
	}
	os.Exit(1)
}
