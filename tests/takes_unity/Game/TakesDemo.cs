using UnityEngine;

// Ordinary game code in Assembly-CSharp, without an .asmdef. It must compile in every kind of build.
public sealed class TakesDemo : MonoBehaviour
{
    static readonly Dial<float> HitstopDial = Takes.Dial("demo_hitstop_ms", 0f, 0f, 250f);
    static readonly Dial<bool> Trail = Takes.Dial("demo_trail", false);
    static readonly Dial<string> Sound = Takes.Dial("demo_sound", "tick", "tick", "thud", "clang");
    static readonly Dial<Color> Tint = Takes.Dial("demo_tint", Color.white);

    public float speed = 5;
    static TakesDemo current;

    public static float Hitstop { get { return HitstopDial.Value; } }
    public static float Speed { get { return current.speed; } }
    public static string Report { get { return Hitstop + " " + Trail.Value + " " + Sound.Value + " " + Tint.Value + " " + Speed + " " + Takes.Busy; } }

    void OnEnable()
    {
        current = this;
        Takes.Bind("demo_speed", () => speed, v => speed = v, 0f, 20f);
        Takes.Moment(() => transform.position = Vector3.zero);
        Takes.Pause(on => enabled = !on);
    }
}
