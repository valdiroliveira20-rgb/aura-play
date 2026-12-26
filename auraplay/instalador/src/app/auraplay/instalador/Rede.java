package app.auraplay.instalador;

import android.content.Context;
import android.os.Build;

import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.cert.Certificate;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509TrustManager;

/** Conexoes sempre por https, com o certificado do servidor conferido. */
final class Rede
{
  private static SSLSocketFactory sAntigos;

  private Rede()
  {
  }

  static HttpURLConnection abrir(Context contexto, String endereco) throws IOException
  {
    HttpsURLConnection c = (HttpsURLConnection) new URL(endereco).openConnection();
    c.setConnectTimeout(20000);
    c.setReadTimeout(30000);
    c.setRequestProperty("User-Agent", "AuraPlay-Instalador");
    c.setRequestProperty("Accept-Encoding", "identity");
    if (Build.VERSION.SDK_INT < 26)
      c.setSSLSocketFactory(antigos(contexto));
    return c;
  }

  /**
   * Android 7.0 e anteriores nao conhecem a autoridade usada hoje pelo GitHub (ISRG Root X1).
   * Aceita o que o aparelho aceita e, alem disso, as autoridades guardadas em res/raw/raizes.pem.
   */
  private static synchronized SSLSocketFactory antigos(Context contexto) throws IOException
  {
    if (sAntigos != null)
      return sAntigos;
    try (InputStream pem = contexto.getResources().openRawResource(R.raw.raizes))
    {
      KeyStore extras = KeyStore.getInstance(KeyStore.getDefaultType());
      extras.load(null, null);
      int n = 0;
      for (Certificate raiz : CertificateFactory.getInstance("X.509").generateCertificates(pem))
        extras.setCertificateEntry("raiz" + n++, raiz);

      X509TrustManager doAparelho = conferente(null);
      X509TrustManager guardadas = conferente(extras);
      SSLContext ssl = SSLContext.getInstance("TLS");
      ssl.init(null, new TrustManager[] {new X509TrustManager()
      {
        @Override
        public void checkServerTrusted(X509Certificate[] cadeia, String tipo) throws CertificateException
        {
          try
          {
            doAparelho.checkServerTrusted(cadeia, tipo);
          }
          catch (CertificateException e)
          {
            guardadas.checkServerTrusted(cadeia, tipo);
          }
        }

        @Override
        public void checkClientTrusted(X509Certificate[] cadeia, String tipo) throws CertificateException
        {
          throw new CertificateException("nao usado");
        }

        @Override
        public X509Certificate[] getAcceptedIssuers()
        {
          return new X509Certificate[0];
        }
      }}, null);
      sAntigos = ssl.getSocketFactory();
      return sAntigos;
    }
    catch (GeneralSecurityException e)
    {
      throw new IOException(e);
    }
  }

  private static X509TrustManager conferente(KeyStore raizes) throws GeneralSecurityException
  {
    TrustManagerFactory f = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
    f.init(raizes);
    for (TrustManager t : f.getTrustManagers())
      if (t instanceof X509TrustManager)
        return (X509TrustManager) t;
    throw new GeneralSecurityException("sem conferente de certificados");
  }
}
