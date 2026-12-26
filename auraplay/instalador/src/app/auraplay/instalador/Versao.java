package app.auraplay.instalador;

import android.content.Context;
import android.os.Build;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;

/** A versao publicada do Aura Play e o pacote certo para o processador deste aparelho. */
final class Versao
{
  final long codigo;
  final String endereco;
  final long tamanho;
  final String sha256;
  final long espaco;

  private Versao(long codigo, JSONObject pacote) throws JSONException
  {
    this.codigo = codigo;
    if (pacote == null)
    {
      endereco = null;
      sha256 = null;
      tamanho = 0;
      espaco = 0;
      return;
    }
    endereco = pacote.getString("endereco");
    tamanho = pacote.getLong("tamanho");
    sha256 = pacote.getString("sha256");
    espaco = pacote.getLong("espaco");
    if (!endereco.startsWith("https://") || tamanho <= 0 || sha256.length() != 64)
      throw new JSONException("lista de versoes invalida");
  }

  boolean compativel()
  {
    return endereco != null;
  }

  static Versao consultar(Context contexto) throws IOException, JSONException
  {
    HttpURLConnection c = Rede.abrir(contexto, contexto.getString(R.string.lista));
    try
    {
      if (c.getResponseCode() != 200)
        throw new IOException("resposta " + c.getResponseCode());
      ByteArrayOutputStream texto = new ByteArrayOutputStream();
      try (InputStream entrada = c.getInputStream())
      {
        byte[] b = new byte[4096];
        for (int n; (n = entrada.read(b)) > 0 && texto.size() < 65536;)
          texto.write(b, 0, n);
      }
      JSONObject lista = new JSONObject(texto.toString("UTF-8"));
      JSONObject pacotes = lista.getJSONObject("pacotes");
      // O Android poe primeiro o tipo que o aparelho roda melhor.
      for (String abi : Build.SUPPORTED_ABIS)
        if (pacotes.has(abi))
          return new Versao(lista.getLong("codigo"), pacotes.getJSONObject(abi));
      return new Versao(lista.getLong("codigo"), null);
    }
    finally
    {
      c.disconnect();
    }
  }
}
