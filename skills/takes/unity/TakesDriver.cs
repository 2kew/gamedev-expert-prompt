#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Starts Takes by itself and runs it once per frame, after everything else. In the Editor the project is the folder
/// that holds Assets. A development build stays off unless it is started with: -takes "C:/path/to/project"
/// </summary>
[DefaultExecutionOrder(32000), DisallowMultipleComponent, AddComponentMenu("")]
internal sealed class TakesDriver : MonoBehaviour
{
    static TakesDriver only;
#if !UNITY_EDITOR
    static string folder;
    static bool looked;
#endif
    bool awake;
    int published;
    [SerializeField, HideInInspector] string memory, draft; // Unity carries these through a script reload during play.

    public static TakesRuntime Runtime { get; private set; }
    public TakesScreen View { get; private set; }

    /// <summary>False in edit mode and in a build without a project folder. Bindings are not even stored then.</summary>
    public static bool Wanted { get { return Folder() != null; } }

    static string Folder()
    {
#if UNITY_EDITOR
        return Application.isPlaying ? Path.GetDirectoryName(Application.dataPath) : null;
#else
        if (looked) return folder;
        looked = true;
        var words = Environment.GetCommandLineArgs();
        var at = Array.IndexOf(words, "-takes");
        if (at >= 0 && at + 1 < words.Length && Directory.Exists(words[at + 1])) folder = Path.GetFullPath(words[at + 1]);
        else if (at >= 0) Debug.LogWarning("Takes is off, because -takes needs the path of an existing project folder.");
        return folder;
#endif
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
    static void Clear()
    {
        only = null;
        Runtime = null;
        TakesRegistry.Shared.Forget();
        TakesOptions.Shared.Reset();
        SceneManager.sceneLoaded -= Loaded;
        SceneManager.sceneLoaded += Loaded;
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    static void Begin()
    {
        if (only != null || !Wanted) return;
        DontDestroyOnLoad(new GameObject("Takes (development only)", typeof(TakesDriver)));
    }

    // Some games clear everything between scenes, including objects marked to survive.
    static void Loaded(Scene scene, LoadSceneMode mode) { Begin(); }

    // Also runs after a script reload during play, when every static has been cleared.
    void OnEnable()
    {
        if (only != null && only != this) { Destroy(gameObject); return; }
        only = this;
        if (!Wanted) return;
        Runtime = new TakesRuntime(Folder(), Application.productName, TakesRegistry.Shared) { Memory = memory };
        Runtime.Start();
        View = new TakesScreen(Runtime, gameObject) { Draft = draft };
        useGUILayout = false;
        awake = false;
    }

    void LateUpdate()
    {
        if (Runtime == null || only != this) return;
        if (!awake) { awake = true; TakesRegistry.WakeStaticDials(); }
        var focused = Application.isFocused || Application.isBatchMode;
        View.Frame(focused);
        draft = View.Draft;
        Runtime.Tick(Time.realtimeSinceStartupAsDouble, Time.unscaledDeltaTime, focused, View.Active);
        if (published == Runtime.Published) return;
        published = Runtime.Published;
        memory = Runtime.Memory;
    }

    void OnGUI() { if (View != null) View.Paint(); }

    void OnDisable()
    {
        if (only != this) return;
        only = null;
        if (Runtime == null) return;
        memory = Runtime.Memory;
        try { Runtime.Stop(); }
        finally { View.Stop(); Runtime = null; View = null; }
    }
}
#endif
