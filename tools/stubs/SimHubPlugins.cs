// Stub di compilazione: solo le firme che il DT Plugin usa (in SimHub si carica il SimHub.Plugins vero).
using System;
using System.Windows.Controls;
using System.Windows.Media;
using GameReaderCommon;

namespace SimHub.Plugins
{
    public class PluginManager { }
    public interface IPlugin
    {
        PluginManager PluginManager { get; set; }
        void Init(PluginManager pluginManager);
        void End(PluginManager pluginManager);
    }
    public interface IDataPlugin : IPlugin
    {
        void DataUpdate(PluginManager pluginManager, ref GameData data);
    }
    public interface IWPFSettings : IPlugin
    {
        Control GetWPFSettingsControl(PluginManager pluginManager);
    }
    public interface IWPFSettingsV2 : IWPFSettings
    {
        ImageSource PictureIcon { get; }
        string LeftMenuTitle { get; }
    }
    [AttributeUsage(AttributeTargets.Class)] public class PluginDescriptionAttribute : Attribute { public PluginDescriptionAttribute(string d) { } }
    [AttributeUsage(AttributeTargets.Class)] public class PluginAuthorAttribute : Attribute { public PluginAuthorAttribute(string a) { } }
    [AttributeUsage(AttributeTargets.Class)] public class PluginNameAttribute : Attribute { public PluginNameAttribute(string n) { } }
}
