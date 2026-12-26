package app.auraplay.instalador;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ClipDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.StatFs;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONException;

import java.io.IOException;
import java.util.Locale;

/**
 * Instalador pequeno do Aura Play. Reconhece o aparelho, baixa o aplicativo completo certo para ele,
 * confere o arquivo e abre a instalacao do proprio Android.
 */
public class Principal extends Activity
{
  static final String APLICATIVO = "app.auraplay.tv";
  private static final String RESULTADO = "app.auraplay.instalador.RESULTADO";
  /** Antes do Android 13, so quem tem esta permissao (o proprio instalador) manda o aviso. */
  private static final String INTERNO = "app.auraplay.instalador.INTERNO";

  private static final String CONTINUAR = "continuar";
  private static final int CONSULTAS = 4;

  private static final int FUNDO = Color.rgb(4, 16, 34);
  private static final int AZUL = Color.rgb(55, 138, 221);
  private static final int AZUL_CLARO = Color.rgb(133, 183, 235);
  private static final int TEXTO = Color.rgb(240, 240, 240);

  private final Handler mTela = new Handler(Looper.getMainLooper());

  private LinearLayout mCentro;
  private ImageView mIcone;
  private TextView mTitulo;
  private TextView mMensagem;
  private TextView mDetalhe;
  private ProgressBar mBarra;
  private Button mPrincipal;
  private Button mSegundo;

  private Versao mVersao;
  private Baixador mBaixador;
  private boolean mNaFrente;
  private boolean mEsperandoPermissao;
  private boolean mEsperandoRemocao;
  private boolean mContinuar;
  /** Confirmacao do Android que chegou com o instalador em segundo plano. */
  private Intent mConfirmacao;

  private final BroadcastReceiver mReceptor = new BroadcastReceiver()
  {
    @Override
    public void onReceive(Context contexto, Intent intent)
    {
      resultado(intent);
    }
  };

  // ---------------------------------------------------------------- ciclo da tela

  @Override
  protected void onCreate(Bundle salvo)
  {
    super.onCreate(salvo);
    setContentView(montarTela());

    IntentFilter filtro = new IntentFilter(RESULTADO);
    if (Build.VERSION.SDK_INT >= 33)
      registerReceiver(mReceptor, filtro, Context.RECEIVER_NOT_EXPORTED);
    else
      registerReceiver(mReceptor, filtro, INTERNO, null);

    limparSessoes();
    // Alguns Androids fecham o aplicativo quando a permissao e dada: ao voltar, continua sozinho.
    mContinuar = salvo != null && salvo.getBoolean(CONTINUAR);
    consultar();
  }

  @Override
  protected void onSaveInstanceState(Bundle salvo)
  {
    super.onSaveInstanceState(salvo);
    salvo.putBoolean(CONTINUAR, mEsperandoPermissao || mEsperandoRemocao);
  }

  @Override
  protected void onResume()
  {
    super.onResume();
    mNaFrente = true;
    if (mConfirmacao != null)
    {
      Intent confirmacao = mConfirmacao;
      mConfirmacao = null;
      abrirConfirmacao(confirmacao);
    }
    else if (mEsperandoPermissao && podeInstalar())
    {
      mEsperandoPermissao = false;
      baixar();
    }
    else if (mEsperandoRemocao && codigoInstalado() < 0)
    {
      mEsperandoRemocao = false;
      comecar();
    }
  }

  @Override
  protected void onPause()
  {
    mNaFrente = false;
    super.onPause();
  }

  @Override
  protected void onDestroy()
  {
    if (mBaixador != null)
      mBaixador.cancelar();
    unregisterReceiver(mReceptor);
    super.onDestroy();
  }

  // ---------------------------------------------------------------- passos

  private void consultar()
  {
    mostrar("Aura Play", "Reconhecendo o seu aparelho…", null, -1);
    botoes(null, null, null, null);
    new Thread(() -> {
      // Logo depois de ligar o aparelho a internet pode demorar alguns segundos.
      for (int vez = 1; vez <= CONSULTAS && !isDestroyed(); vez++)
      {
        try
        {
          Versao versao = Versao.consultar(this);
          naTela(() -> pronto(versao));
          return;
        }
        catch (IOException | JSONException e)
        {
          if (vez < CONSULTAS)
          {
            SystemClock.sleep(2000L * vez);
            continue;
          }
        }
        naTela(() -> {
          mostrar("Sem conexão", "Não consegui falar com o servidor do Aura Play. Confira a internet e a data do aparelho.",
              null, Integer.MIN_VALUE);
          botoes("Tentar de novo", this::consultar, null, null);
        });
      }
    }, "consulta").start();
  }

  private void pronto(Versao versao)
  {
    mVersao = versao;
    if (!versao.compativel())
    {
      mostrar("Aparelho não compatível", "O Aura Play precisa de um aparelho Android com processador ARM. Este usa "
          + Build.SUPPORTED_ABIS[0] + ".", aparelho(), Integer.MIN_VALUE);
      botoes("Fechar", this::finish, null, null);
      return;
    }

    long instalado = codigoInstalado();
    boolean continuar = mContinuar;
    mContinuar = false;
    if (continuar && podeInstalar() && instalado < versao.codigo)
      comecar();
    else if (instalado >= versao.codigo)
    {
      mostrar("Tudo certo", "O Aura Play já está instalado e atualizado.", aparelho(), Integer.MIN_VALUE);
      botoes("Abrir o Aura Play", this::abrirAplicativo, "Instalar de novo", this::comecar);
    }
    else
    {
      mostrar(instalado < 0 ? "Aura Play" : "Nova versão do Aura Play", "TV, filmes, rádio e vídeos",
          aparelho() + "  ·  " + mega(versao.tamanho), Integer.MIN_VALUE);
      botoes(instalado < 0 ? "Instalar" : "Atualizar", this::comecar, null, null);
    }
  }

  private void comecar()
  {
    long livre = new StatFs(Environment.getDataDirectory().getPath()).getAvailableBytes();
    if (livre < mVersao.espaco)
    {
      mostrar("Pouco espaço livre", "O aparelho tem " + mega(livre) + " livres e o Aura Play precisa de cerca de "
          + mega(mVersao.espaco) + ". Remova aplicativos que não usa e volte aqui.", null, Integer.MIN_VALUE);
      botoes("Verificar de novo", this::comecar, "Liberar espaço",
          () -> abrirAjuste(new Intent(Settings.ACTION_MANAGE_APPLICATIONS_SETTINGS)));
      return;
    }
    if (!podeInstalar())
    {
      mEsperandoPermissao = true;
      mostrar("Falta uma permissão", "O Android pede sua autorização para este aplicativo instalar o Aura Play. "
          + "Na próxima tela, ative a opção para “Instalar Aura Play” e volte.", null, Integer.MIN_VALUE);
      botoes("Abrir a permissão", this::pedirPermissao, null, null);
      return;
    }
    baixar();
  }

  private boolean podeInstalar()
  {
    // Antes do Android 8 quem pergunta e a propria tela de instalacao.
    return Build.VERSION.SDK_INT < 26 || getPackageManager().canRequestPackageInstalls();
  }

  private void pedirPermissao()
  {
    abrirAjuste(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
  }

  private void baixar()
  {
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    mostrar("Baixando o Aura Play", "Pode deixar esta tela aberta. Se a internet cair, continuo de onde parou.",
        "0 de " + mega(mVersao.tamanho), 0);
    botoes(null, null, "Cancelar", this::cancelar);

    mBaixador = new Baixador(this, mVersao, new Baixador.Ouvinte()
    {
      @Override
      public void andamento(long feito, boolean semInternet)
      {
        naTela(() -> {
          if (mBaixador == null)
            return;
          int parte = (int) (feito * 1000 / mVersao.tamanho);
          mBarra.setProgress(parte);
          mDetalhe.setText(semInternet ? "Sem internet. Tentando de novo…"
              : mega(feito) + " de " + mega(mVersao.tamanho) + "  ·  " + parte / 10 + "%");
        });
      }

      @Override
      public void conferido(int sessao)
      {
        naTela(() -> {
          if (mBaixador != null)
            instalar(sessao);
        });
      }

      @Override
      public void falhou(Baixador.Falha falha)
      {
        naTela(() -> {
          if (mBaixador == null)
            return;
          mBaixador = null;
          semTelaLigada();
          switch (falha)
          {
            case ESPACO:
              erro("Pouco espaço livre", "O espaço do aparelho acabou durante o download. Libere cerca de "
                  + mega(mVersao.espaco) + " e tente de novo.");
              break;
            case ARQUIVO:
              erro("O arquivo veio com defeito", "O download não passou na conferência e foi apagado. Tente de novo.");
              break;
            default:
              erro("O download parou", "A internet ficou fora por muito tempo. Confira a conexão e tente de novo.");
          }
        });
      }
    });
    mBaixador.start();
  }

  private void cancelar()
  {
    if (mBaixador != null)
      mBaixador.cancelar();
    mBaixador = null;
    semTelaLigada();
    pronto(mVersao);
  }

  private void instalar(int sessao)
  {
    mBaixador = null;
    mostrar("Quase lá", "Confirme a instalação na tela do Android.", null, -1);
    // Se a pessoa sair da confirmacao sem responder, tem como voltar.
    botoes(null, null, "Recomeçar", () -> {
      limparSessoes();
      comecar();
    });
    // O Android preenche o resultado neste aviso, por isso ele precisa aceitar mudancas.
    int marcas = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
    PendingIntent aviso = PendingIntent.getBroadcast(this, sessao, new Intent(RESULTADO).setPackage(getPackageName()), marcas);
    try (PackageInstaller.Session s = getPackageManager().getPackageInstaller().openSession(sessao))
    {
      s.commit(aviso.getIntentSender());
    }
    catch (IOException | RuntimeException e)
    {
      semTelaLigada();
      erro("A instalação não começou", "O Android não aceitou abrir a instalação. Tente de novo.");
    }
  }

  private void resultado(Intent intent)
  {
    int estado = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
    String motivo = String.valueOf(intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));

    if (estado == PackageInstaller.STATUS_PENDING_USER_ACTION)
    {
      @SuppressWarnings("deprecation")
      Intent confirmacao = intent.getParcelableExtra(Intent.EXTRA_INTENT);
      if (confirmacao == null)
        erro("A instalação não abriu", "O Android não mostrou a confirmação. Tente de novo.");
      else if (mNaFrente)
        abrirConfirmacao(confirmacao);
      else
        mConfirmacao = confirmacao;
      return;
    }

    semTelaLigada();
    if (estado == PackageInstaller.STATUS_SUCCESS)
    {
      mostrar("Aura Play instalado", "Já pode abrir. Este instalador não é mais necessário.", null, Integer.MIN_VALUE);
      botoes("Abrir o Aura Play", this::abrirAplicativo, "Remover o instalador", () -> remover(getPackageName()));
    }
    else if (estado == PackageInstaller.STATUS_FAILURE_ABORTED)
      erro("Instalação cancelada", "A confirmação não foi aceita. Para instalar, toque em Tentar de novo e confirme.");
    else if (estado == PackageInstaller.STATUS_FAILURE_STORAGE || motivo.contains("INSUFFICIENT_STORAGE"))
      erro("Pouco espaço livre", "Libere cerca de " + mega(mVersao.espaco) + " no aparelho e tente de novo.");
    else if (codigoInstalado() >= 0 && (estado == PackageInstaller.STATUS_FAILURE_CONFLICT
        || motivo.contains("UPDATE_INCOMPATIBLE") || motivo.contains("VERSION_DOWNGRADE")))
    {
      mostrar("Há uma versão antiga", "A versão instalada neste aparelho não aceita a nova por cima. "
          + "Remova a antiga e a instalação continua. Os ajustes feitos nela serão apagados.", null, Integer.MIN_VALUE);
      botoes("Remover a antiga", () -> {
        mEsperandoRemocao = true;
        remover(APLICATIVO);
      }, "Agora não", this::finish);
    }
    else if (estado == PackageInstaller.STATUS_FAILURE_BLOCKED)
      erro("Instalação bloqueada", "Uma proteção do aparelho impediu a instalação. " + motivo);
    else if (estado == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE)
      erro("Aparelho não compatível", "O Android recusou o aplicativo neste aparelho. " + motivo);
    else
      erro("A instalação falhou", "Mande uma foto desta tela para o suporte. Motivo: " + motivo);
  }

  private void abrirConfirmacao(Intent confirmacao)
  {
    try
    {
      startActivity(confirmacao);
    }
    catch (ActivityNotFoundException | SecurityException e)
    {
      semTelaLigada();
      erro("A instalação não abriu", "Este aparelho não mostrou a confirmação do Android. Tente de novo.");
    }
  }

  private void erro(String titulo, String mensagem)
  {
    mostrar(titulo, mensagem, null, Integer.MIN_VALUE);
    botoes("Tentar de novo", this::comecar, "Fechar", this::finish);
  }

  // ---------------------------------------------------------------- aparelho

  private long codigoInstalado()
  {
    try
    {
      PackageInfo info = getPackageManager().getPackageInfo(APLICATIVO, 0);
      return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
    }
    catch (PackageManager.NameNotFoundException e)
    {
      return -1;
    }
  }

  private boolean ehTv()
  {
    PackageManager pm = getPackageManager();
    return pm.hasSystemFeature(PackageManager.FEATURE_LEANBACK) || pm.hasSystemFeature("amazon.hardware.fire_tv");
  }

  private String aparelho()
  {
    String tipo = getPackageManager().hasSystemFeature("amazon.hardware.fire_tv") ? "Fire TV"
        : ehTv() ? "TV com Android" : getResources().getConfiguration().smallestScreenWidthDp >= 600 ? "Tablet" : "Celular";
    return tipo + "  ·  Android " + Build.VERSION.RELEASE;
  }

  private void abrirAplicativo()
  {
    PackageManager pm = getPackageManager();
    Intent abrir = ehTv() ? pm.getLeanbackLaunchIntentForPackage(APLICATIVO) : null;
    if (abrir == null)
      abrir = pm.getLaunchIntentForPackage(APLICATIVO);
    if (abrir == null)
      return;
    startActivity(abrir);
    finish();
  }

  private void remover(String pacote)
  {
    abrirAjuste(new Intent(Intent.ACTION_DELETE, Uri.parse("package:" + pacote)));
  }

  private void abrirAjuste(Intent intent)
  {
    try
    {
      startActivity(intent);
    }
    catch (ActivityNotFoundException | SecurityException e)
    {
      // Alguns aparelhos de TV nao tem a tela direta: abre os ajustes gerais.
      startActivity(new Intent(Settings.ACTION_SETTINGS));
    }
  }

  /** Um download interrompido deixa espaco ocupado ate a sessao ser descartada. */
  private void limparSessoes()
  {
    PackageInstaller instalador = getPackageManager().getPackageInstaller();
    for (PackageInstaller.SessionInfo s : instalador.getMySessions())
    {
      try
      {
        instalador.abandonSession(s.getSessionId());
      }
      catch (SecurityException e)
      {
        // Sessao que o Android ja encerrou.
      }
    }
  }

  private void semTelaLigada()
  {
    getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
  }

  private void naTela(Runnable acao)
  {
    mTela.post(() -> {
      if (!isFinishing() && !isDestroyed())
        acao.run();
    });
  }

  private static String mega(long bytes)
  {
    return String.format(Locale.ROOT, "%d MB", Math.round(bytes / 1e6));
  }

  // ---------------------------------------------------------------- tela

  /** barra: de 0 a 1000 mostra o andamento; -1 mostra espera; MIN_VALUE esconde. */
  private void mostrar(String titulo, String mensagem, String detalhe, int barra)
  {
    mTitulo.setText(titulo);
    mMensagem.setText(mensagem);
    mDetalhe.setText(detalhe);
    mDetalhe.setVisibility(detalhe == null ? View.GONE : View.VISIBLE);
    mBarra.setVisibility(barra == Integer.MIN_VALUE ? View.GONE : View.VISIBLE);
    mBarra.setIndeterminate(barra == -1);
    if (barra >= 0)
      mBarra.setProgress(barra);
  }

  private void botoes(String um, Runnable acaoUm, String dois, Runnable acaoDois)
  {
    botao(mPrincipal, um, acaoUm);
    botao(mSegundo, dois, acaoDois);
    if (um != null)
      mPrincipal.requestFocus();
    else if (dois != null)
      mSegundo.requestFocus();
  }

  private static void botao(Button b, String texto, Runnable acao)
  {
    b.setVisibility(texto == null ? View.GONE : View.VISIBLE);
    b.setText(texto);
    b.setOnClickListener(acao == null ? null : v -> acao.run());
  }

  private View montarTela()
  {
    ScrollView rolagem = new ScrollView(this);
    rolagem.setFillViewport(true);
    rolagem.setFitsSystemWindows(true);
    rolagem.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,
        new int[] {FUNDO, Color.rgb(7, 26, 56), Color.rgb(12, 44, 92)}));

    LinearLayout centro = new LinearLayout(this);
    centro.setOrientation(LinearLayout.VERTICAL);
    centro.setGravity(Gravity.CENTER);
    mCentro = centro;
    rolagem.addView(centro, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

    ImageView icone = new ImageView(this);
    mIcone = icone;
    icone.setImageResource(R.drawable.ic_launcher);
    icone.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
    centro.addView(icone);

    mTitulo = texto(26, TEXTO);
    mTitulo.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
    centro.addView(mTitulo);

    mMensagem = texto(16, Color.argb(204, 255, 255, 255));
    mMensagem.setLineSpacing(0, 1.25f);
    mMensagem.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    centro.addView(mMensagem);

    mBarra = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
    mBarra.setMax(1000);
    LayerDrawable trilho = new LayerDrawable(new Drawable[] {arredondado(Color.argb(38, 255, 255, 255), 3),
        new ClipDrawable(arredondado(AZUL, 3), Gravity.START, ClipDrawable.HORIZONTAL)});
    trilho.setId(0, android.R.id.background);
    trilho.setId(1, android.R.id.progress);
    mBarra.setProgressDrawable(trilho);
    mBarra.setIndeterminateTintList(ColorStateList.valueOf(AZUL));
    centro.addView(mBarra);

    mDetalhe = texto(14, AZUL_CLARO);
    centro.addView(mDetalhe);

    mPrincipal = criarBotao(AZUL, Color.WHITE);
    centro.addView(mPrincipal);
    mSegundo = criarBotao(Color.argb(26, 255, 255, 255), TEXTO);
    centro.addView(mSegundo);
    ajustarTela();
    return rolagem;
  }

  /** Celular deitado tem pouca altura: tudo encolhe para o botao continuar a vista. */
  private void ajustarTela()
  {
    Configuration c = getResources().getConfiguration();
    boolean baixa = c.screenHeightDp < 480;
    int largura = dp(Math.min(baixa ? 460 : 400, c.screenWidthDp - 48));
    int texto = ViewGroup.LayoutParams.WRAP_CONTENT;
    int icone = dp(baixa ? 52 : 88);
    int botao = dp(baixa ? 46 : 52);
    int margem = dp(baixa ? 10 : 32);
    mCentro.setPadding(dp(24), margem, dp(24), margem);
    mIcone.setLayoutParams(medidas(icone, icone, 0));
    mTitulo.setTextSize(baixa ? 22 : 26);
    mTitulo.setLayoutParams(medidas(largura, texto, baixa ? 8 : 24));
    mMensagem.setTextSize(baixa ? 14 : 16);
    mMensagem.setLayoutParams(medidas(largura, texto, baixa ? 4 : 8));
    mBarra.setLayoutParams(medidas(largura, dp(6), baixa ? 14 : 28));
    mDetalhe.setLayoutParams(medidas(largura, texto, baixa ? 6 : 14));
    mPrincipal.setLayoutParams(medidas(largura, botao, baixa ? 14 : 28));
    mSegundo.setLayoutParams(medidas(largura, botao, 12));
  }

  @Override
  public void onConfigurationChanged(Configuration nova)
  {
    super.onConfigurationChanged(nova);
    ajustarTela();
  }

  private TextView texto(int tamanho, int cor)
  {
    TextView t = new TextView(this);
    t.setTextSize(tamanho);
    t.setTextColor(cor);
    t.setGravity(Gravity.CENTER);
    return t;
  }

  private Button criarBotao(int cor, int corTexto)
  {
    Button b = new Button(this);
    b.setAllCaps(false);
    b.setTextSize(16);
    b.setTextColor(corTexto);
    b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
    b.setStateListAnimator(null);
    // No controle remoto, o botao escolhido ganha um contorno branco bem visivel.
    GradientDrawable focado = arredondado(cor, 26);
    focado.setStroke(dp(3), Color.WHITE);
    StateListDrawable estados = new StateListDrawable();
    estados.addState(new int[] {android.R.attr.state_focused}, focado);
    estados.addState(new int[] {}, arredondado(cor, 26));
    b.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.argb(60, 255, 255, 255)), estados, null));
    return b;
  }

  private GradientDrawable arredondado(int cor, int raio)
  {
    GradientDrawable g = new GradientDrawable();
    g.setColor(cor);
    g.setCornerRadius(dp(raio));
    return g;
  }

  private LinearLayout.LayoutParams medidas(int largura, int altura, int acima)
  {
    LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(largura, altura);
    p.topMargin = dp(acima);
    return p;
  }

  private int dp(int valor)
  {
    return Math.round(valor * getResources().getDisplayMetrics().density);
  }
}
