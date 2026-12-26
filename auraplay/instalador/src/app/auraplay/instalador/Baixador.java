package app.auraplay.instalador;

import android.content.Context;
import android.content.pm.PackageInstaller;
import android.os.SystemClock;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/**
 * Baixa o aplicativo direto para a area de instalacao do Android, sem guardar uma segunda copia:
 * em TV Stick o espaco e curto. Queda de internet retoma do ponto em que parou.
 */
final class Baixador extends Thread
{
  enum Falha { INTERNET, ESPACO, ARQUIVO }

  interface Ouvinte
  {
    void andamento(long feito, boolean semInternet);

    void conferido(int sessao);

    void falhou(Falha falha);
  }

  private static final int TENTATIVAS = 12;

  private final Context mContexto;
  private final Versao mVersao;
  private final Ouvinte mOuvinte;
  private volatile boolean mCancelado;
  private volatile HttpURLConnection mConexao;
  private long mFeito;

  Baixador(Context contexto, Versao versao, Ouvinte ouvinte)
  {
    super("download");
    mContexto = contexto.getApplicationContext();
    mVersao = versao;
    mOuvinte = ouvinte;
  }

  void cancelar()
  {
    mCancelado = true;
    interrupt();
    HttpURLConnection c = mConexao;
    if (c != null)
      new Thread(c::disconnect, "cancelar").start();
  }

  @Override
  public void run()
  {
    PackageInstaller instalador = mContexto.getPackageManager().getPackageInstaller();
    int id = -1;
    Falha falha = null;
    try
    {
      PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
      p.setAppPackageName(Principal.APLICATIVO);
      p.setSize(mVersao.tamanho);
      id = instalador.createSession(p);
      try (PackageInstaller.Session sessao = instalador.openSession(id);
          OutputStream saida = sessao.openWrite("AuraPlay.apk", 0, mVersao.tamanho))
      {
        MessageDigest soma = MessageDigest.getInstance("SHA-256");
        falha = receber(saida, soma);
        if (falha == null && !mVersao.sha256.equalsIgnoreCase(hex(soma.digest())))
          falha = Falha.ARQUIVO;
        if (falha == null)
          sessao.fsync(saida);
      }
    }
    catch (IOException | RuntimeException e)
    {
      // Aqui so chegam erros de gravacao; os de internet sao tratados em receber().
      falha = Falha.ESPACO;
    }
    catch (NoSuchAlgorithmException e)
    {
      falha = Falha.ARQUIVO;
    }

    if (mCancelado || falha != null)
    {
      if (id != -1)
        descartar(instalador, id);
      if (!mCancelado)
        mOuvinte.falhou(falha);
      return;
    }
    mOuvinte.conferido(id);
  }

  /** Devolve null quando o arquivo veio inteiro. Lanca IOException so se a gravacao falhar. */
  private Falha receber(OutputStream saida, MessageDigest soma) throws IOException
  {
    byte[] b = new byte[65536];
    long avisado = 0;
    int seguidas = 0;
    while (mFeito < mVersao.tamanho && !mCancelado)
    {
      long antes = mFeito;
      HttpURLConnection c = null;
      try
      {
        c = Rede.abrir(mContexto, mVersao.endereco);
        mConexao = c;
        if (mFeito > 0)
          c.setRequestProperty("Range", "bytes=" + mFeito + "-");
        int resposta = c.getResponseCode();
        if (resposta != 200 && resposta != 206)
          throw new IOException("resposta " + resposta);
        InputStream entrada = c.getInputStream();
        // Servidor que ignorou o pedido de retomada manda desde o comeco: pula o que ja temos.
        long pular = resposta == 200 ? mFeito : 0;
        for (int n; !mCancelado && (n = entrada.read(b)) > 0;)
        {
          int inicio = (int) Math.min(pular, n);
          pular -= inicio;
          int util = n - inicio;
          if (util == 0)
            continue;
          if (mFeito + util > mVersao.tamanho)
            return Falha.ARQUIVO;
          gravar(saida, b, inicio, util);
          soma.update(b, inicio, util);
          mFeito += util;
          long agora = SystemClock.elapsedRealtime();
          if (agora - avisado > 200)
          {
            avisado = agora;
            mOuvinte.andamento(mFeito, false);
          }
        }
      }
      catch (Gravacao e)
      {
        throw e;
      }
      catch (IOException e)
      {
        // Internet caiu: espera e continua do mesmo ponto.
      }
      finally
      {
        mConexao = null;
        if (c != null)
          c.disconnect();
      }

      if (mFeito >= mVersao.tamanho || mCancelado)
        break;
      seguidas = mFeito > antes ? 1 : seguidas + 1;
      if (seguidas > TENTATIVAS)
        return Falha.INTERNET;
      mOuvinte.andamento(mFeito, true);
      SystemClock.sleep(mCancelado ? 0 : Math.min(15000, 1000L * seguidas));
    }
    mOuvinte.andamento(mFeito, false);
    return null;
  }

  private static final class Gravacao extends IOException
  {
    Gravacao(IOException causa)
    {
      super(causa);
    }
  }

  private static void gravar(OutputStream saida, byte[] b, int inicio, int quanto) throws Gravacao
  {
    try
    {
      saida.write(b, inicio, quanto);
    }
    catch (IOException e)
    {
      throw new Gravacao(e);
    }
  }

  private static void descartar(PackageInstaller instalador, int id)
  {
    try
    {
      instalador.abandonSession(id);
    }
    catch (SecurityException e)
    {
      // Ja encerrada pelo Android.
    }
  }

  private static String hex(byte[] b)
  {
    StringBuilder s = new StringBuilder(b.length * 2);
    for (byte x : b)
      s.append(Character.forDigit(x >> 4 & 15, 16)).append(Character.forDigit(x & 15, 16));
    return s.toString();
  }
}
