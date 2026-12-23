using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Text;

namespace FedeDashboard
{
    /// <summary>Dati della prova letti dalla memoria condivisa di Assetto Corsa Rally (stesse pagine di AC / ACC; temperature in kelvin).</summary>
    public class AcrData
    {
        public double Clock = double.NaN, Dist, Spline;
        public string Stage = "", Car = "";
        public bool Blank;                       // pausa, menu o replay: la fisica e' tutta a zero
        public double Speed, MaxRpm, BrakeBias, Tc, Abs;
        public double Water = double.NaN, Air = double.NaN, Road = double.NaN;
        public readonly double[] TyreT = new double[4], TyreP = new double[4], BrakeT = new double[4];
    }

    public sealed class AcrReader : IDisposable
    {
        MemoryMappedFile[] files;
        MemoryMappedViewAccessor[] views;
        DateTime retry = DateTime.MinValue;
        static readonly string[] Names = { "Local\\acpmf_physics", "Local\\acpmf_graphics", "Local\\acpmf_static" };

        bool Open()
        {
            if (views != null) return true;
            if (DateTime.UtcNow < retry) return false;
            retry = DateTime.UtcNow.AddSeconds(2);
            var f = new MemoryMappedFile[3]; var v = new MemoryMappedViewAccessor[3];
            try
            {
                for (int i = 0; i < 3; i++)
                {
                    f[i] = MemoryMappedFile.OpenExisting(Names[i], MemoryMappedFileRights.Read);
                    v[i] = f[i].CreateViewAccessor(0, 0, MemoryMappedFileAccess.Read);
                }
                files = f; views = v;
                FedeLog.Write("AC Rally: memoria condivisa aperta");
                return true;
            }
            catch
            {
                for (int i = 0; i < 3; i++) { if (v[i] != null) v[i].Dispose(); if (f[i] != null) f[i].Dispose(); }
                return false;
            }
        }

        public void Dispose()
        {
            if (views == null) return;
            foreach (var v in views) v.Dispose();
            foreach (var f in files) f.Dispose();
            views = null; files = null;
        }

        static string Str(MemoryMappedViewAccessor a, int off, int chars)
        {
            var sb = new StringBuilder();
            for (int i = 0; i < chars; i++) { char c = a.ReadChar(off + i * 2); if (c == '\0') break; sb.Append(c); }
            return sb.ToString().Trim();
        }

        /// <summary>"02:14.873" (o con i due punti) -> secondi; NaN se e' vuoto.</summary>
        public static double ParseClock(string s)
        {
            if (string.IsNullOrWhiteSpace(s)) return double.NaN;
            var p = s.Trim().Split(':', '.');
            if (p.Length < 3 || p.Length > 4) return double.NaN;
            double t = 0; int n;
            for (int i = 0; i < p.Length - 1; i++) { if (!int.TryParse(p[i], out n) || n < 0) return double.NaN; t = t * 60 + n; }
            string f = p[p.Length - 1];
            if (!int.TryParse(f, out n) || n < 0) return double.NaN;
            return t + n / Math.Pow(10, f.Length);
        }

        /// <summary>Kelvin -> gradi C (se il gioco un giorno li desse gia' in gradi restano come sono); NaN senza dato.</summary>
        static double Deg(float k) { return k == 0 || float.IsNaN(k) ? double.NaN : (k > 200 ? k - 273.15 : k); }

        public AcrData Read()
        {
            if (!Open()) return null;
            try
            {
                var ph = views[0]; var gr = views[1]; var st = views[2];
                var d = new AcrData
                {
                    Speed = ph.ReadSingle(28), Tc = ph.ReadSingle(204), Abs = ph.ReadSingle(252),
                    Air = Deg(ph.ReadSingle(288)), Road = Deg(ph.ReadSingle(292)), BrakeBias = ph.ReadSingle(564),
                    MaxRpm = ph.ReadInt32(588), Water = Deg(ph.ReadSingle(712)),
                    Clock = ParseClock(Str(gr, 12, 15)), Dist = gr.ReadSingle(156),
                    Car = Str(st, 68, 33), Stage = Str(st, 134, 33), Spline = st.ReadSingle(SplineOffset)
                };
                for (int i = 0; i < 4; i++)
                {
                    d.TyreP[i] = ph.ReadSingle(88 + i * 4);
                    d.TyreT[i] = Deg(ph.ReadSingle(152 + i * 4));
                    d.BrakeT[i] = Deg(ph.ReadSingle(348 + i * 4));
                }
                d.Blank = double.IsNaN(d.Air) && double.IsNaN(d.Road) && double.IsNaN(d.TyreT[0]) && double.IsNaN(d.TyreT[3]);
                return d;
            }
            catch (Exception ex) { FedeLog.Error("memoria AC Rally", ex); Dispose(); return null; }
        }

        const int SplineOffset = 520;
    }

    /// <summary>
    /// Cronometro della prova: il tempo e' sempre quello del gioco. Partenza = l'orologio passa da 0 a piu' di 0;
    /// arrivo = l'orologio si ferma mentre l'auto continua ad avanzare. Tiene il miglior tempo per auto + prova, con il
    /// passaggio in ogni punto, cosi' il delta e' in tempo reale.
    /// </summary>
    public class RallyTracker
    {
        readonly string dir;
        public RallyTracker(string folder) { dir = folder; }

        const double Step = 10, FinishRoll = 15, SameStart = 60;

        string stage = "", car = "";
        double spline, start = double.NaN, lastClock = double.NaN, far, frozenDist, maxV;
        bool running, finished;
        List<double[]> cur = new List<double[]>();
        double[][] best;                        // {metri dalla partenza, secondi}; l'ultimo punto e' il traguardo

        public double Time = double.NaN, Last = double.NaN, Best = double.NaN, Delta = double.NaN;
        public double Done { get { return double.IsNaN(start) ? double.NaN : Math.Max(0, far - start); } }
        /// <summary>Lunghezza della prova: si sa dopo averla finita una volta.</summary>
        public double Length = double.NaN;
        public double Average { get { return Time > 3 && Done > 20 ? Done / Time * 3.6 : double.NaN; } }
        public double MaxSpeed { get { return maxV; } }
        public bool Finished { get { return finished; } }

        public void Update(AcrData d)
        {
            if (d.Stage != stage || d.Car != car || Math.Abs(d.Spline - spline) > 0.5)
            {
                stage = d.Stage; car = d.Car; spline = d.Spline;
                ResetRun(); start = double.NaN; Last = double.NaN; best = null; Best = double.NaN; Length = double.NaN;
            }
            double c = d.Clock;
            if (double.IsNaN(c)) { if (!finished) ResetRun(); lastClock = double.NaN; return; }      // menu
            if (d.Blank) { return; }                                                                  // pausa o replay
            if (c <= 0)
            {
                // sulla linea di partenza
                if (running || finished || double.IsNaN(start) || Math.Abs(d.Dist - start) > 1) { ResetRun(); start = far = d.Dist; LoadRef(); }
                Time = 0; lastClock = 0;
                return;
            }
            if (!double.IsNaN(lastClock) && c < lastClock - 0.001) { ResetRun(); start = double.NaN; }    // prova ricominciata senza vedere lo zero
            if (!running && !finished)
            {
                if (lastClock == 0 && !double.IsNaN(start)) { running = true; far = start; frozenDist = d.Dist; cur.Add(new[] { 0.0, 0.0 }); }
                else { Time = c; lastClock = c; return; }                                              // plugin avviato a prova in corso: solo il tempo
            }
            if (finished) { lastClock = c; return; }
            if (c > lastClock)
            {
                Time = c;
                frozenDist = d.Dist;
                maxV = Math.Max(maxV, d.Speed);
                if (d.Dist > far) far = d.Dist;
                double m = far - start;
                if (m - cur[cur.Count - 1][0] >= Step) cur.Add(new[] { m, c });
                Delta = best != null && m > 1 ? c - At(best, m) : double.NaN;
                if (m < Length - 40) Thirds(m, c);
            }
            else if (d.Dist > frozenDist + FinishRoll && far - start > 300) Finish(c);
            lastClock = c;
        }

        // terzi della prova (le 3 barre sotto il delta): verde = guadagnato sul migliore, giallo = perso
        readonly double[] thirdDelta = { double.NaN, double.NaN, double.NaN };
        void Thirds(double m, double t)
        {
            if (best == null || !(Length > 0)) return;
            for (int k = 0; k < 3; k++)
                if (double.IsNaN(thirdDelta[k]) && m >= Length * (k + 1) / 3 - (k == 2 ? 30 : 0)) thirdDelta[k] = t - At(best, m);
        }
        public string ThirdColor(int k)
        {
            double d = thirdDelta[k];
            if (double.IsNaN(d)) return "";
            if (k > 0 && !double.IsNaN(thirdDelta[k - 1])) d -= thirdDelta[k - 1];
            return d <= 0 ? "#FF00E676" : "#FFFFD600";
        }

        void Finish(double t)
        {
            finished = true; running = false;
            Time = t; Last = t;
            double m = far - start;
            Thirds(Math.Max(m, Length), t);
            if (cur[cur.Count - 1][0] < m) cur.Add(new[] { m, t });
            Length = m;
            Delta = double.IsNaN(Best) ? double.NaN : t - Best;
            FedeLog.Write("AC Rally: prova finita " + stage + " (" + car + ") " + t.ToString("0.000", CultureInfo.InvariantCulture) + " s, " + m.ToString("0", CultureInfo.InvariantCulture) + " m");
            if (double.IsNaN(Best) || t < Best) { best = cur.ToArray(); Best = t; Save(); }
        }

        void ResetRun()
        {
            running = finished = false; for (int k = 0; k < 3; k++) thirdDelta[k] = double.NaN; cur = new List<double[]>(); maxV = 0; Delta = double.NaN; Time = double.NaN; far = double.IsNaN(start) ? 0 : start;
        }

        static double At(double[][] a, double x)
        {
            int lo = 0, hi = a.Length - 1;
            if (x >= a[hi][0]) return a[hi][1];
            while (hi - lo > 1) { int k = (lo + hi) / 2; if (a[k][0] <= x) lo = k; else hi = k; }
            double w = a[hi][0] - a[lo][0];
            return w <= 0 ? a[lo][1] : a[lo][1] + (a[hi][1] - a[lo][1]) * (x - a[lo][0]) / w;
        }

        // ---- un file per auto + prova + punto di partenza (la stessa strada puo' avere piu' prove)
        static string Clean(string s)
        {
            var sb = new StringBuilder();
            foreach (char ch in s) sb.Append(char.IsLetterOrDigit(ch) || ch == '-' ? ch : '_');
            return sb.ToString();
        }

        string Prefix(bool withCar) { return Clean(stage) + "_" + spline.ToString("0", CultureInfo.InvariantCulture) + "~" + (withCar ? Clean(car) + "~" : ""); }

        string FindFile(string prefix)
        {
            if (!Directory.Exists(dir)) return null;
            foreach (var f in Directory.GetFiles(dir, prefix + "*.txt"))
            {
                string n = Path.GetFileNameWithoutExtension(f);
                double s;
                if (double.TryParse(n.Substring(n.LastIndexOf('~') + 1), NumberStyles.Float, CultureInfo.InvariantCulture, out s) && Math.Abs(s - start) < SameStart) return f;
            }
            return null;
        }

        void LoadRef()
        {
            best = null; Best = double.NaN; Length = double.NaN;
            try
            {
                string f = FindFile(Prefix(true));
                if (f != null) { best = ReadFile(f); if (best != null) { Best = best[best.Length - 1][1]; Length = best[best.Length - 1][0]; } }
                if (best == null && (f = FindFile(Prefix(false))) != null)
                {
                    var o = ReadFile(f);                    // fatta con un'altra auto: serve solo la lunghezza
                    if (o != null) Length = o[o.Length - 1][0];
                }
            }
            catch (Exception ex) { FedeLog.Error("lettura prova", ex); }
        }

        static double[][] ReadFile(string f)
        {
            var l = new List<double[]>();
            foreach (var tok in File.ReadAllText(f).Split(new[] { ' ', '\n', '\r' }, StringSplitOptions.RemoveEmptyEntries))
            {
                var kv = tok.Split(':'); double a, b;
                if (kv.Length == 2 && double.TryParse(kv[0], NumberStyles.Float, CultureInfo.InvariantCulture, out a) && double.TryParse(kv[1], NumberStyles.Float, CultureInfo.InvariantCulture, out b)) l.Add(new[] { a, b });
            }
            return l.Count >= 3 ? l.ToArray() : null;
        }

        void Save()
        {
            try
            {
                Directory.CreateDirectory(dir);
                string f = FindFile(Prefix(true)) ?? Path.Combine(dir, Prefix(true) + start.ToString("0", CultureInfo.InvariantCulture) + ".txt");
                var sb = new StringBuilder();
                foreach (var p in best) sb.Append(p[0].ToString("0.#", CultureInfo.InvariantCulture)).Append(':').Append(p[1].ToString("0.###", CultureInfo.InvariantCulture)).Append(' ');
                File.WriteAllText(f, sb.ToString());
            }
            catch (Exception ex) { FedeLog.Error("salvataggio prova", ex); }
        }
    }
}
