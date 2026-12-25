#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class TakesBatch
{
    public static void Play() { EditorApplication.EnterPlaymode(); }

    // Input handling, color space and render pipeline of the throwaway project. A restart applies the input handling.
    public static void Setup()
    {
        var words = System.Environment.GetCommandLineArgs();
        foreach (var what in words[System.Array.IndexOf(words, "-setup") + 1].Split(','))
        {
            if (what == "Linear") PlayerSettings.colorSpace = ColorSpace.Linear;
            else if (what == "Gamma") PlayerSettings.colorSpace = ColorSpace.Gamma;
            else if (what == "Urp") Urp();
            else
            {
                var settings = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset")[0]);
                settings.FindProperty("activeInputHandler").intValue = what == "New" ? 1 : what == "Both" ? 2 : 0;
                settings.ApplyModifiedPropertiesWithoutUndo();
            }
        }
        AssetDatabase.SaveAssets();
    }
    // By name, so this file compiles without the package.
    static void Urp()
    {
        const string space = "UnityEngine.Rendering.Universal.", home = ", Unity.RenderPipelines.Universal.Runtime";
        var renderer = ScriptableObject.CreateInstance(System.Type.GetType(space + "UniversalRendererData" + home, true));
        AssetDatabase.CreateAsset(renderer, "Assets/Renderer.asset");
        var pipeline = (UnityEngine.Rendering.RenderPipelineAsset)System.Type.GetType(space + "UniversalRenderPipelineAsset" + home, true).GetMethod("Create").Invoke(null, new object[] { renderer });
        AssetDatabase.CreateAsset(pipeline, "Assets/Pipeline.asset");
        UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline = pipeline;
    }

    static void Build(bool development, ScriptingImplementation backend, string folder)
    {
        PlayerSettings.SetScriptingBackend(UnityEditor.Build.NamedBuildTarget.Standalone, backend);
        PlayerSettings.productName = "TakesTest";
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
            scenes = new[] { "Assets/Main.unity" }, target = BuildTarget.StandaloneWindows64, targetGroup = BuildTargetGroup.Standalone,
            locationPathName = "Builds/" + folder + "/TakesTest.exe", options = development ? BuildOptions.Development : BuildOptions.None });
        Debug.Log("BUILD " + folder + " " + report.summary.result);
        if (report.summary.result != BuildResult.Succeeded) EditorApplication.Exit(1);
    }
    public static void Mono() { Build(true, ScriptingImplementation.Mono2x, "mono-dev"); Build(false, ScriptingImplementation.Mono2x, "mono-release"); }
    public static void Il2cpp() { Build(true, ScriptingImplementation.IL2CPP, "il2cpp-dev"); }
}
#endif
