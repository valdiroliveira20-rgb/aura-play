// Mantem o Aura Play do computador atualizado sozinho.
//
// O Aura Play abre este programa junto com ele. Aqui: procura versao nova, baixa em segundo plano,
// confere a assinatura e deixa pronta. A troca so acontece com o Aura Play fechado, leva poucos
// segundos e, se algo falhar, volta tudo como estava. Os dados da pessoa (portable_data) nunca sao tocados.
//
// O atualizador antigo sai do lugar por troca de nome, o que o Windows permite com ele aberto.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Microsoft.Win32;

[assembly: AssemblyTitle("Atualizador do Aura Play")]
[assembly: AssemblyProduct("Aura Play")]

static class Atualizador
{
    const string Lista = "https://raw.githubusercontent.com/valdiroliveira20-rgb/aura-play/main/auraplay/instalador.json";
    // Parte publica da assinatura definitiva do Aura Play: so pacote assinado por ela e aceito.
    const string Chave = "<RSAKeyValue><Modulus>nwdsCvqugq/hUZCDl7sVgFoDUR25CpJIV/Mz42Ca5zHaTRbN57dYcIfXfe/d60sNbL+StZMCDRuOH8bVw+SYcydnanPc8mTImOsUGBNWKdoBSK8Cpouh3k2/KkaprS/sJwOf8bzyBTawc+7RjUb9KN87Vnb9iLUQEbBK2SlrJjnJpWAIrZB3A+786LXlX0wIZr3cEPF0dUsHpOiWZx2akTJbIDXj1/YMNLIWy+siA14kyhPyLUgEX1vPGXRJuhl+9eg++7RlBEx/5N/XW6V+h702BQn0urFWuXV4OMu1+cVWrfFfqtughTzVvI9dM4v8icVdDR1/5wW7tGAUHaqPmQ==</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>";
    const string Versao = "versao-auraplay.txt";
    const string Conteudo = "arquivos-auraplay.txt";
    const string AoLigar = @"Software\Microsoft\Windows\CurrentVersion\RunOnce";

    static string raiz, area, novo, antigo, pacote, pronta;

    [STAThread]
    static int Main(string[] args)
    {
        raiz = Path.GetDirectoryName(Path.GetFullPath(Assembly.GetExecutingAssembly().Location));
        area = Path.Combine(raiz, "atualizacao");
        novo = Path.Combine(area, "novo");
        antigo = Path.Combine(area, "antigo");
        pacote = Path.Combine(area, "pacote.zip");
        pronta = Path.Combine(area, "pronta.txt");

        bool primeiro;
        using (new Mutex(true, "AuraPlayAtualizador-" + Marca(), out primeiro))
        {
            if (!primeiro)
                return 0;
            try
            {
                Process.GetCurrentProcess().PriorityClass = ProcessPriorityClass.BelowNormal;
                Directory.CreateDirectory(area);
                Trabalhar();
                return 0;
            }
            catch (Exception e)
            {
                Anotar("parou: " + e);
                return 1;
            }
        }
    }

    static void Trabalhar()
    {
        Apagar(antigo);
        if (File.Exists(pronta) && Pronta() <= Instalada())
            Limpar();

        // Aberto: procura de tempos em tempos (sem internet, em 10 minutos). Fechado: instala e termina.
        // Ao ligar o computador ja ha versao pronta: instala antes de tudo, sem esperar a internet.
        var proxima = DateTime.UtcNow.AddSeconds(Aberto() ? 20 : 0);
        for (; ;)
        {
            if (!Aberto() && Pronta() > 0 && (Trocar() || !Aberto()))
                return;
            if (DateTime.UtcNow >= proxima)
            {
                try
                {
                    Procurar();
                    proxima = DateTime.UtcNow.AddHours(6);
                }
                catch (Exception e)
                {
                    Anotar("sem atualizar agora: " + e.Message);
                    proxima = DateTime.UtcNow.AddMinutes(10);
                }
            }
            for (int i = 0; i < 20 && Aberto(); i++)
                Thread.Sleep(500);
            if (!Aberto() && Pronta() == 0)
                return;
        }
    }

    /// Versao baixada e conferida, ou 0. Anotacao estragada por queda de energia conta como nenhuma.
    static long Pronta()
    {
        long v;
        return File.Exists(pronta) && long.TryParse(File.ReadAllText(pronta).Trim(), out v) && v > 0 ? v : 0;
    }

    /// Grava de verdade no disco: depois de uma queda de energia o arquivo esta inteiro ou nao existe.
    static void Gravar(Stream de, string para)
    {
        using (var s = new FileStream(para, FileMode.Create, FileAccess.Write))
        {
            de.CopyTo(s);
            s.Flush(true);
        }
    }

    // ------------------------------------------------------------ procurar e baixar

    static void Procurar()
    {
        ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072;
        string texto;
        // So para teste: a assinatura continua sendo exigida.
        string lista = Environment.GetEnvironmentVariable("AURA_LISTA") ?? Lista;
        using (var r = Pedir(lista, 0).GetResponse())
        using (var s = new StreamReader(r.GetResponseStream(), Encoding.UTF8))
            texto = s.ReadToEnd();
        var tudo = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(texto);
        if (!tudo.ContainsKey("windows"))
            return;
        var w = (Dictionary<string, object>)tudo["windows"];
        long codigo = Convert.ToInt64(w["codigo"]), tamanho = Convert.ToInt64(w["tamanho"]);
        string endereco = (string)w["endereco"], sha = ((string)w["sha256"]).ToLowerInvariant();

        if (codigo <= Instalada())
            return;
        if (Pronta() == codigo)
            return;
        if (!Assinado("AuraPlay-Windows " + codigo + " " + tamanho + " " + sha, (string)w["assinatura"]))
            throw new InvalidDataException("assinatura da lista nao confere");
        if (new DriveInfo(Path.GetPathRoot(raiz)).AvailableFreeSpace < tamanho * 5)
            throw new IOException("pouco espaco livre no disco");

        // Pedaco de outra versao nao serve.
        string dono = pacote + ".sha256";
        if (!File.Exists(dono) || File.ReadAllText(dono) != sha)
        {
            Limpar();
            File.WriteAllText(dono, sha);
        }
        Anotar("baixando a versao " + codigo);
        Baixar(endereco, tamanho);
        if (Sha(pacote) != sha)
        {
            Limpar();
            throw new InvalidDataException("o arquivo veio com defeito");
        }
        Preparar();
        Gravar(new MemoryStream(Encoding.ASCII.GetBytes(codigo.ToString())), pronta);
        File.Delete(pacote);
        File.Delete(dono);
        // Quem desliga o computador sem fechar o Aura Play recebe a versao nova ao ligar de novo.
        MarcarAoLigar(true);
        Anotar("versao " + codigo + " pronta; entra quando o Aura Play fechar");
    }

    static HttpWebRequest Pedir(string endereco, long desde)
    {
        var c = (HttpWebRequest)WebRequest.Create(endereco);
        c.UserAgent = "AuraPlay-Atualizador";
        c.Timeout = c.ReadWriteTimeout = 30000;
        if (desde > 0)
            c.AddRange(desde);
        return c;
    }

    static void Baixar(string endereco, long tamanho)
    {
        for (int falhas = 0; ;)
        {
            long feito = File.Exists(pacote) ? new FileInfo(pacote).Length : 0;
            if (feito == tamanho)
                return;
            if (feito > tamanho)
            {
                File.Delete(pacote);
                feito = 0;
            }
            try
            {
                using (var r = (HttpWebResponse)Pedir(endereco, feito).GetResponse())
                using (var e = r.GetResponseStream())
                using (var s = new FileStream(pacote, r.StatusCode == HttpStatusCode.PartialContent ? FileMode.Append : FileMode.Create))
                {
                    var b = new byte[65536];
                    for (int n; (n = e.Read(b, 0, b.Length)) > 0;)
                    {
                        s.Write(b, 0, n);
                        falhas = 0;
                        if (s.Length > tamanho)
                            throw new InvalidDataException("arquivo maior que o esperado");
                    }
                }
            }
            catch (Exception e)
            {
                if (!(e is WebException || e is IOException) || ++falhas > 5)
                    throw;
                Thread.Sleep(3000 * falhas);
            }
        }
    }

    // ------------------------------------------------------------ preparar e trocar

    static bool Protegido(string nome)
    {
        string p = nome.Split('/')[0].ToLowerInvariant();
        return p == "portable_data" || p == "atualizacao";
    }

    /// Separa so o que mudou, para a troca ser curta.
    static void Preparar()
    {
        Apagar(novo);
        using (var z = ZipFile.OpenRead(pacote))
            foreach (var item in z.Entries)
            {
                const string pasta = "AuraPlay/";
                if (!item.FullName.StartsWith(pasta) || item.FullName.EndsWith("/"))
                    continue;
                string nome = item.FullName.Substring(pasta.Length);
                string destino = Path.GetFullPath(Path.Combine(novo, nome));
                if (Protegido(nome) || !destino.StartsWith(novo + "\\", StringComparison.OrdinalIgnoreCase))
                    continue;
                if (nome != Versao && Igual(item, Path.Combine(raiz, nome)))
                    continue;
                Directory.CreateDirectory(Path.GetDirectoryName(destino));
                using (var e = item.Open())
                    Gravar(e, destino);
            }
        if (!File.Exists(Path.Combine(novo, Versao)))
            throw new InvalidDataException("pacote incompleto");
    }

    static bool Igual(ZipArchiveEntry item, string atual)
    {
        if (!File.Exists(atual) || new FileInfo(atual).Length != item.Length)
            return false;
        using (var a = new BufferedStream(item.Open(), 65536))
        using (var b = new BufferedStream(File.Open(atual, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete), 65536))
            for (int x; ;)
            {
                x = a.ReadByte();
                if (x != b.ReadByte())
                    return false;
                if (x < 0)
                    return true;
            }
    }

    /// Devolve false se foi desfeita.
    static bool Trocar()
    {
        // Se faltar energia no meio, ao ligar o computador continua de onde parou.
        MarcarAoLigar(true);
        var nomes = new List<string>();
        foreach (var f in Directory.GetFiles(novo, "*", SearchOption.AllDirectories))
            nomes.Add(f.Substring(novo.Length + 1));
        // O numero da versao entra por ultimo: so conta como atualizado quando tudo entrou.
        nomes.Remove(Versao);
        nomes.Add(Versao);

        var sobras = Sobras();
        var feitos = new List<string>();
        try
        {
            foreach (var nome in nomes)
            {
                if (Aberto())
                    throw new IOException("o Aura Play foi aberto durante a troca");
                feitos.Add(nome);
                Colocar(Path.Combine(novo, nome), Path.Combine(raiz, nome), Path.Combine(antigo, nome));
            }
        }
        catch (Exception e)
        {
            Anotar("a troca falhou e foi desfeita: " + e.Message);
            for (int i = feitos.Count - 1; i >= 0; i--)
            {
                string n = Path.Combine(novo, feitos[i]), atual = Path.Combine(raiz, feitos[i]), velho = Path.Combine(antigo, feitos[i]);
                if (File.Exists(velho))
                    Colocar(velho, atual, n);
                else if (File.Exists(atual) && !File.Exists(n))
                    Mover(atual, n);
            }
            return false;
        }
        foreach (var nome in sobras)
        {
            try
            {
                File.Delete(Path.Combine(raiz, nome));
            }
            catch (Exception e)
            {
                Anotar("sobrou " + nome + ": " + e.Message);
            }
        }
        Anotar("atualizado para " + Instalada());
        Limpar();
        Apagar(antigo);
        return true;
    }

    /// Troca de uma vez so: em nenhum instante o arquivo fica faltando.
    static void Colocar(string de, string atual, string copia)
    {
        if (!File.Exists(atual))
        {
            Mover(de, atual);
            return;
        }
        Directory.CreateDirectory(Path.GetDirectoryName(copia));
        Insistir(() => File.Replace(de, atual, copia, true));
    }

    /// Arquivos que a versao anterior trazia e a nova nao traz mais.
    static List<string> Sobras()
    {
        var sobras = new List<string>();
        string velha = Path.Combine(raiz, Conteudo), nova = Path.Combine(novo, Conteudo);
        if (!File.Exists(velha) || !File.Exists(nova))
            return sobras;
        var ficam = new HashSet<string>(File.ReadAllLines(nova), StringComparer.OrdinalIgnoreCase);
        foreach (var nome in File.ReadAllLines(velha))
        {
            string atual = Path.GetFullPath(Path.Combine(raiz, nome));
            if (nome != "" && !ficam.Contains(nome) && !Protegido(nome) && File.Exists(atual)
                && atual.StartsWith(raiz + "\\", StringComparison.OrdinalIgnoreCase))
                sobras.Add(nome.Replace('/', '\\'));
        }
        return sobras;
    }

    static void Mover(string de, string para)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(para));
        Insistir(() => File.Move(de, para));
    }

    /// Antivirus costuma segurar arquivo recem-criado por um instante.
    static void Insistir(Action acao)
    {
        for (int vez = 0; ; vez++)
        {
            try
            {
                acao();
                return;
            }
            catch (Exception e)
            {
                if (vez == 10 || !(e is IOException || e is UnauthorizedAccessException))
                    throw;
                Thread.Sleep(300);
            }
        }
    }

    // ------------------------------------------------------------ apoio

    static bool Aberto()
    {
        bool aberto = false;
        foreach (var p in Process.GetProcessesByName("AuraPlay"))
            using (p)
            {
                try
                {
                    aberto |= Path.GetDirectoryName(p.MainModule.FileName).Equals(raiz, StringComparison.OrdinalIgnoreCase);
                }
                catch (InvalidOperationException)
                {
                    // Fechou agora.
                }
                catch (System.ComponentModel.Win32Exception)
                {
                    // Abrindo, fechando ou de outro usuario: na duvida, espera.
                    aberto = true;
                }
            }
        return aberto;
    }

    static long Instalada()
    {
        long v;
        string f = Path.Combine(raiz, Versao);
        return File.Exists(f) && long.TryParse(File.ReadAllText(f).Trim(), out v) ? v : 0;
    }

    static bool Assinado(string texto, string assinatura)
    {
        using (var rsa = new RSACryptoServiceProvider())
        {
            rsa.PersistKeyInCsp = false;
            rsa.FromXmlString(Chave);
            return rsa.VerifyData(Encoding.UTF8.GetBytes(texto), CryptoConfig.MapNameToOID("SHA256"), Convert.FromBase64String(assinatura));
        }
    }

    static string Hex(byte[] b)
    {
        return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant();
    }

    static string Sha(string arquivo)
    {
        using (var h = SHA256.Create())
        using (var f = File.OpenRead(arquivo))
            return Hex(h.ComputeHash(f));
    }

    /// Cada pasta instalada tem o seu atualizador.
    static string Marca()
    {
        using (var h = SHA256.Create())
            return Hex(h.ComputeHash(Encoding.UTF8.GetBytes(raiz.ToLowerInvariant()))).Substring(0, 16);
    }

    static void MarcarAoLigar(bool sim)
    {
        try
        {
            using (var k = Registry.CurrentUser.CreateSubKey(AoLigar))
                if (sim)
                    k.SetValue("AuraPlay-" + Marca(), "\"" + Path.Combine(raiz, "Atualizador.exe") + "\"");
                else
                    k.DeleteValue("AuraPlay-" + Marca(), false);
        }
        catch (Exception e)
        {
            Anotar("ao ligar: " + e.Message);
        }
    }

    static void Limpar()
    {
        File.Delete(pronta);
        File.Delete(pacote);
        File.Delete(pacote + ".sha256");
        Apagar(novo);
        MarcarAoLigar(false);
    }

    static void Apagar(string pasta)
    {
        try
        {
            if (Directory.Exists(pasta))
                Directory.Delete(pasta, true);
        }
        catch (Exception e)
        {
            if (!(e is IOException || e is UnauthorizedAccessException))
                throw;
            // Este programa ainda roda de la: sai na proxima vez.
        }
    }

    static void Anotar(string texto)
    {
        try
        {
            string f = Path.Combine(area, "registro.txt");
            if (File.Exists(f) && new FileInfo(f).Length > 200000)
                File.Delete(f);
            File.AppendAllText(f, DateTime.Now.ToString("dd/MM/yyyy HH:mm:ss ") + texto + "\r\n");
        }
        catch (IOException)
        {
        }
    }
}
