#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

/// <summary>Strict JSON. Objects are Dictionary, arrays are List, numbers are double. Never uses the system culture.</summary>
internal static class TakesJson
{
    const int MaxDepth = 32;

    /// <summary>False for anything that is not one complete JSON value, such as a half-written file.</summary>
    public static bool TryParse(string text, out object value)
    {
        value = null;
        if (text == null) return false;
        var reader = new Reader { text = text, at = text.Length > 0 && text[0] == '\uFEFF' ? 1 : 0 };
        try
        {
            var result = reader.Value(0);
            reader.Space();
            if (reader.at != text.Length) return false;
            value = result;
            return true;
        }
        catch (FormatException) { return false; }
    }

    public static Dictionary<string, object> ParseObject(string text)
    {
        object value;
        return TryParse(text, out value) ? value as Dictionary<string, object> : null;
    }

    public static string Write(object value)
    {
        var to = new StringBuilder();
        Write(to, value);
        return to.ToString();
    }

    /// <summary>The shortest decimal that names this float, so 0.35f is 0.35 and not 0.349999994.</summary>
    public static double FromFloat(float value)
    {
        if (float.IsNaN(value) || float.IsInfinity(value)) return value;
        return double.Parse(value.ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
    }

    static void Write(StringBuilder to, object value)
    {
        if (value == null) to.Append("null");
        else if (value is string) Quote(to, (string)value);
        else if (value is bool) to.Append((bool)value ? "true" : "false");
        else if (value is double) Number(to, (double)value);
        else if (value is int) to.Append(((int)value).ToString(CultureInfo.InvariantCulture));
        else if (value is long) to.Append(((long)value).ToString(CultureInfo.InvariantCulture));
        else if (value is IDictionary<string, object>)
        {
            to.Append('{');
            var first = true;
            foreach (var pair in (IDictionary<string, object>)value)
            {
                if (!first) to.Append(',');
                first = false;
                Quote(to, pair.Key);
                to.Append(':');
                Write(to, pair.Value);
            }
            to.Append('}');
        }
        else if (value is IEnumerable)
        {
            to.Append('[');
            var first = true;
            foreach (var item in (IEnumerable)value)
            {
                if (!first) to.Append(',');
                first = false;
                Write(to, item);
            }
            to.Append(']');
        }
        else throw new ArgumentException("Not a JSON value: " + value.GetType());
    }

    static void Number(StringBuilder to, double value)
    {
        if (double.IsNaN(value) || double.IsInfinity(value)) { to.Append("null"); return; }
        if (value == 0) { to.Append('0'); return; }
        var text = value.ToString("R", CultureInfo.InvariantCulture);
        if (double.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture) != value) text = value.ToString("G17", CultureInfo.InvariantCulture);
        to.Append(text);
    }

    static void Quote(StringBuilder to, string text)
    {
        to.Append('"');
        foreach (var c in text)
        {
            if (c == '"' || c == '\\') to.Append('\\').Append(c);
            else if (c == '\n') to.Append("\\n");
            else if (c == '\r') to.Append("\\r");
            else if (c == '\t') to.Append("\\t");
            else if (c < ' ' || c >= '\uD800' && c <= '\uDFFF' || c == '\u2028' || c == '\u2029')
                to.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
            else to.Append(c);
        }
        to.Append('"');
    }

    struct Reader
    {
        public string text;
        public int at;

        char Peek { get { return at < text.Length ? text[at] : '\0'; } }
        static FormatException Bad() { return new FormatException(); }

        public void Space()
        {
            while (at < text.Length && (text[at] == ' ' || text[at] == '\n' || text[at] == '\r' || text[at] == '\t')) at++;
        }

        void Expect(string word)
        {
            if (string.CompareOrdinal(text, at, word, 0, word.Length) != 0) throw Bad();
            at += word.Length;
        }

        public object Value(int depth)
        {
            if (depth > MaxDepth) throw Bad();
            Space();
            switch (Peek)
            {
                case '{': return Object(depth);
                case '[': return Array(depth);
                case '"': return String();
                case 't': Expect("true"); return true;
                case 'f': Expect("false"); return false;
                case 'n': Expect("null"); return null;
                default: return Number();
            }
        }

        object Object(int depth)
        {
            var result = new Dictionary<string, object>(StringComparer.Ordinal);
            at++;
            Space();
            if (Peek == '}') { at++; return result; }
            for (;;)
            {
                Space();
                if (Peek != '"') throw Bad();
                var key = String();
                Space();
                Expect(":");
                result[key] = Value(depth + 1);
                Space();
                if (Peek == '}') { at++; return result; }
                Expect(",");
            }
        }

        object Array(int depth)
        {
            var result = new List<object>();
            at++;
            Space();
            if (Peek == ']') { at++; return result; }
            for (;;)
            {
                result.Add(Value(depth + 1));
                Space();
                if (Peek == ']') { at++; return result; }
                Expect(",");
            }
        }

        string String()
        {
            var result = new StringBuilder();
            for (at++; at < text.Length; at++)
            {
                var c = text[at];
                if (c == '"') { at++; return result.ToString(); }
                if (c < ' ') throw Bad();
                if (c != '\\') { result.Append(c); continue; }
                at++;
                switch (Peek)
                {
                    case '"': case '\\': case '/': result.Append(text[at]); break;
                    case 'b': result.Append('\b'); break;
                    case 'f': result.Append('\f'); break;
                    case 'n': result.Append('\n'); break;
                    case 'r': result.Append('\r'); break;
                    case 't': result.Append('\t'); break;
                    case 'u':
                        var code = 0;
                        if (at + 4 >= text.Length) throw Bad();
                        for (var i = 0; i < 4; i++)
                        {
                            var digit = Hex(text[++at]);
                            if (digit < 0) throw Bad();
                            code = code * 16 + digit;
                        }
                        result.Append((char)code);
                        break;
                    default: throw Bad();
                }
            }
            throw Bad();
        }

        object Number()
        {
            var start = at;
            if (Peek == '-') at++;
            if (Peek == '0') at++; else Digits();
            if (Peek == '.') { at++; Digits(); }
            if (Peek == 'e' || Peek == 'E')
            {
                at++;
                if (Peek == '+' || Peek == '-') at++;
                Digits();
            }
            double value;
            if (!double.TryParse(text.Substring(start, at - start), NumberStyles.Float, CultureInfo.InvariantCulture, out value) || double.IsInfinity(value)) throw Bad();
            return value;
        }

        void Digits()
        {
            var start = at;
            while (Peek >= '0' && Peek <= '9') at++;
            if (at == start) throw Bad();
        }
    }

    public static int Hex(char c)
    {
        return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    }
}
#endif
