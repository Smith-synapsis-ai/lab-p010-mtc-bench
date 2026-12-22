// mtcclient makes one TLS connection with BoringSSL and requires a verified certificate chain AND host name.
// `bssl client -root-certs` checks the chain but has no option to check the host name, and it cannot take
// landmark subtree hashes; this is the smallest program that does both.
//
//   mtcclient <host> <port> <name> <ca.pem>                  libssl's built-in X.509 verifier (crypto/x509)
//   mtcclient --pki <host> <port> <name> <ca.pem>            BoringSSL's libpki path builder
//   mtcclient --subtrees <file> <host> <port> <name> <ca>    libpki, trusting the landmark subtree hashes in <file>
//                                                            (lines: <CA id> <log> <start> <end> <base64 SHA-256>)
// Exit 0 only when the handshake finished and the certificate and the host name were verified.
#include <netdb.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include <algorithm>
#include <fstream>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include <openssl/base64.h>
#include <openssl/err.h>
#include <openssl/pool.h>
#include <openssl/ssl.h>
#include <openssl/x509.h>

#include "pki/cert_errors.h"
#include "pki/certificate_policies.h"
#include "pki/encode_values.h"
#include "pki/parse_values.h"
#include "pki/parsed_certificate.h"
#include "pki/path_builder.h"
#include "pki/pem.h"
#include "pki/simple_path_builder_delegate.h"
#include "pki/trust_store.h"
#include "pki/trust_store_in_memory.h"

using namespace bssl;

static std::string g_name;
static std::shared_ptr<const ParsedCertificate> g_ca;
static std::shared_ptr<const TrustedSubtreeSet> g_subtrees;
static bool g_refused = false;

// Prints libpki's own errors, one per line, without its "Certificate i=0" headings.
static ssl_verify_result_t Refuse(const std::string &errors) {
  g_refused = true;
  std::istringstream in(errors);
  std::string line;
  while (std::getline(in, line)) {
    if (!line.empty() && line.compare(0, 5, "-----") != 0) printf("error: libpki: %s\n", line.c_str());
  }
  return ssl_verify_invalid;
}

static int Connect(const char *host, const char *port) {
  addrinfo hints = {}, *res = nullptr;
  hints.ai_socktype = SOCK_STREAM;
  if (getaddrinfo(host, port, &hints, &res) != 0) return -1;
  int fd = -1;
  for (addrinfo *ai = res; ai != nullptr; ai = ai->ai_next) {
    fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
    if (fd >= 0 && connect(fd, ai->ai_addr, ai->ai_addrlen) == 0) break;
    if (fd >= 0) close(fd);
    fd = -1;
  }
  freeaddrinfo(res);
  return fd;
}

// The libpki verifier, installed as BoringSSL's custom verify callback.
static ssl_verify_result_t VerifyWithPki(SSL *ssl, uint8_t *out_alert) {
  *out_alert = SSL_AD_BAD_CERTIFICATE;
  const STACK_OF(CRYPTO_BUFFER) *chain = SSL_get0_peer_certificates(ssl);
  if (chain == nullptr || sk_CRYPTO_BUFFER_num(chain) == 0) return ssl_verify_invalid;
  CRYPTO_BUFFER *leaf_buf = sk_CRYPTO_BUFFER_value(chain, 0);
  printf("server certificate: %zu bytes\n", CRYPTO_BUFFER_len(leaf_buf));

  CertErrors parse_errors;
  auto leaf = ParsedCertificate::Create(UpRef(leaf_buf), {}, &parse_errors);
  if (!leaf) {
    return Refuse("cannot parse the server certificate: " + parse_errors.ToDebugString());
  }
  TrustStoreInMemory store;
  CertificateTrust trust = CertificateTrust::ForTrustAnchor();
  trust.trusted_subtrees = g_subtrees;
  store.AddCertificate(g_ca, trust);

  der::GeneralizedTime now;
  if (!der::EncodePosixTimeAsGeneralizedTime(time(nullptr), &now)) return ssl_verify_invalid;
  SimplePathBuilderDelegate delegate(2048, SimplePathBuilderDelegate::DigestPolicy::kStrong);
  CertPathBuilder builder(leaf, &store, &delegate, now, KeyPurpose::SERVER_AUTH, InitialExplicitPolicy::kFalse,
                          {der::Input(kAnyPolicyOid)}, InitialPolicyMappingInhibit::kFalse,
                          InitialAnyPolicyInhibit::kFalse);
  CertPathBuilder::Result result = builder.Run();
  if (!result.HasValidPath()) {
    const CertPathBuilderResultPath *path = result.GetBestPathPossiblyInvalid();
    std::string errors = path ? path->errors.ToDebugString(path->certs) : "";
    return Refuse(errors.empty() ? "no path to the trusted CA" : errors);
  }
  UniquePtr<X509> x509(X509_parse_from_buffer(leaf_buf));
  if (!x509 || X509_check_host(x509.get(), g_name.data(), g_name.size(), 0, nullptr) != 1) {
    return Refuse("host name " + g_name + " does not match the certificate");
  }
  return ssl_verify_ok;
}

static bool LoadSubtrees(const char *file) {
  std::ifstream in(file);
  std::string line;
  std::map<uint16_t, std::vector<TrustedSubtree>> logs;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    std::istringstream fields(line);
    std::string id, b64;
    unsigned log;
    TrustedSubtree st;
    if (!(fields >> id >> log >> st.range.start >> st.range.end >> b64)) return false;
    uint8_t buf[48];
    size_t len;
    if (!EVP_DecodeBase64(buf, &len, sizeof(buf), reinterpret_cast<const uint8_t *>(b64.data()), b64.size()) ||
        len != st.hash.size()) {
      return false;
    }
    std::copy(buf, buf + len, st.hash.begin());
    logs[static_cast<uint16_t>(log)].push_back(st);
  }
  std::vector<LogTrustedSubtrees> all;
  for (auto &[log, list] : logs) {
    std::sort(list.begin(), list.end(),
              [](const TrustedSubtree &a, const TrustedSubtree &b) { return a.range < b.range; });
    all.push_back({log, list});
  }
  g_subtrees = TrustedSubtreeSet::Create(std::move(all));
  return g_subtrees != nullptr;
}

int main(int argc, char **argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  bool pki = false;
  int i = 1;
  for (; i < argc && strncmp(argv[i], "--", 2) == 0; i++) {
    pki = true;
    if (strcmp(argv[i], "--subtrees") == 0 && i + 1 < argc) {
      if (!LoadSubtrees(argv[++i])) {
        printf("cannot read the subtree list %s\n", argv[i]);
        return 2;
      }
    } else if (strcmp(argv[i], "--pki") != 0) {
      return 2;
    }
  }
  if (argc - i != 4) {
    fprintf(stderr, "usage: mtcclient [--pki | --subtrees FILE] host port name ca.pem\n");
    return 2;
  }
  const char *host = argv[i], *port = argv[i + 1], *ca_file = argv[i + 3];
  g_name = argv[i + 2];

  UniquePtr<SSL_CTX> ctx(SSL_CTX_new(TLS_method()));
  if (pki) {
    std::ifstream in(ca_file);
    std::stringstream pem;
    pem << in.rdbuf();
    std::string text = pem.str();
    PEMTokenizer tok(text, std::vector<std::string>{"CERTIFICATE"});
    CertErrors errors;
    if (tok.GetNext()) {
      const std::string &der = tok.data();
      g_ca = ParsedCertificate::Create(
          UniquePtr<CRYPTO_BUFFER>(CRYPTO_BUFFER_new(reinterpret_cast<const uint8_t *>(der.data()), der.size(), nullptr)),
          {}, &errors);
    }
    if (!g_ca) {
      printf("libpki: cannot load the CA certificate: %s\n", errors.ToDebugString().c_str());
      return 1;
    }
    SSL_CTX_set_custom_verify(ctx.get(), SSL_VERIFY_PEER, VerifyWithPki);
  } else {
    if (!SSL_CTX_load_verify_locations(ctx.get(), ca_file, nullptr)) {
      printf("cannot load the CA certificate\n");
      ERR_print_errors_fp(stdout);
      return 1;
    }
    SSL_CTX_set_verify(ctx.get(), SSL_VERIFY_PEER, nullptr);
  }

  int fd = Connect(host, port);
  if (fd < 0) {
    perror("connect");
    return 1;
  }
  UniquePtr<SSL> ssl(SSL_new(ctx.get()));
  SSL_set_tlsext_host_name(ssl.get(), g_name.c_str());
  if (!pki && !X509_VERIFY_PARAM_set1_host(SSL_get0_param(ssl.get()), g_name.data(), g_name.size())) return 1;
  SSL_set_fd(ssl.get(), fd);
  int ret = SSL_connect(ssl.get());
  if (ret != 1) {
    if (g_refused) return 1;  // the reason is printed already; BoringSSL's queue only adds CERTIFICATE_VERIFY_FAILED
    printf("handshake failed (%s)\n", SSL_error_description(SSL_get_error(ssl.get(), ret)));
    long verify = SSL_get_verify_result(ssl.get());
    // X509_V_ERR_INVALID_CALL is only the initial value: the handshake ended before any certificate was checked.
    if (!pki && verify != X509_V_OK && verify != X509_V_ERR_INVALID_CALL) printf("verify error: %ld (%s)\n", verify, X509_verify_cert_error_string(verify));
    ERR_print_errors_fp(stdout);
    return 1;
  }
  printf("verified: yes (%s), host name %s, %s, server key signature %s\n", pki ? "libpki" : "crypto/x509", g_name.c_str(),
         SSL_get_version(ssl.get()),
         SSL_get_signature_algorithm_name(SSL_get_peer_signature_algorithm(ssl.get()), 0));
  SSL_shutdown(ssl.get());
  close(fd);
  return 0;
}
