param(
    [ValidateSet('List','Apply')][string]$Mode = 'List',
    [string]$Manifest,
    [switch]$PreservePosition
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Collections.Generic;
[StructLayout(LayoutKind.Sequential)]
public struct WallpaperRect { public int Left, Top, Right, Bottom; }
[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
public struct DisplayDevice {
    public int cb;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string DeviceName;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceString;
    public int StateFlags;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceID;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceKey;
}
[ComImport, Guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B"),
 InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IDesktopWallpaper {
    void SetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorID,
                      [MarshalAs(UnmanagedType.LPWStr)] string wallpaper);
    void GetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorID,
                      [MarshalAs(UnmanagedType.LPWStr)] out string wallpaper);
    [PreserveSig]
    int GetMonitorDevicePathAt(uint index,
                      [MarshalAs(UnmanagedType.LPWStr)] out string monitorID);
    [PreserveSig]
    int GetMonitorDevicePathCount(out uint count);
    [PreserveSig]
    int GetMonitorRECT([MarshalAs(UnmanagedType.LPWStr)] string monitorID,
                        out WallpaperRect rect);
    void SetBackgroundColor(uint color);
    void GetBackgroundColor(out uint color);
    void SetPosition(int position);
}
public class WallpaperMonitor {
    public string Id {get;set;}
    public int Width {get;set;}
    public int Height {get;set;}
    public int Left {get;set;}
    public int Top {get;set;}
    public string Name {get;set;}
    public int? Number {get;set;}
    public bool Primary {get;set;}
}
public static class DesktopControl {
    [DllImport("user32.dll")]
    static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool EnumDisplayDevices(string name, uint index, ref DisplayDevice device, uint flags);
    static DisplayDevice NewDisplayDevice() {
        return new DisplayDevice { cb = Marshal.SizeOf(typeof(DisplayDevice)) };
    }
    static void FindDisplay(WallpaperMonitor monitor) {
        for (uint i = 0; ; i++) {
            var adapter = NewDisplayDevice();
            if (!EnumDisplayDevices(null, i, ref adapter, 0)) break;
            if ((adapter.StateFlags & 1) == 0) continue;
            for (uint j = 0; ; j++) {
                var device = NewDisplayDevice();
                if (!EnumDisplayDevices(adapter.DeviceName, j, ref device, 1)) break;
                if ((device.StateFlags & 1) == 0 ||
                    !String.Equals(device.DeviceID, monitor.Id, StringComparison.OrdinalIgnoreCase)) continue;
                if (monitor.Name != null) {
                    monitor.Name = null;
                    monitor.Number = null;
                    monitor.Primary = false;
                    return;
                }
                monitor.Name = adapter.DeviceName;
                monitor.Primary = (adapter.StateFlags & 4) != 0;
                const string prefix = @"\\.\DISPLAY";
                int number;
                if (adapter.DeviceName.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) &&
                    Int32.TryParse(adapter.DeviceName.Substring(prefix.Length), out number) && number > 0)
                    monitor.Number = number;
            }
        }
    }
    static IDesktopWallpaper Open() {
        return (IDesktopWallpaper)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD")));
    }
    public static WallpaperMonitor[] List() {
        IntPtr old = SetThreadDpiAwarenessContext(new IntPtr(-4));
        IDesktopWallpaper d = null;
        try {
            try { d = Open(); }
            catch (Exception ex) { throw new InvalidOperationException("DesktopWallpaper COM activation failed", ex); }
            uint count;
            int hr = d.GetMonitorDevicePathCount(out count);
            if (hr != 0) throw new InvalidOperationException(
                String.Format("GetMonitorDevicePathCount failed: 0x{0:X8}", hr));
            var result = new List<WallpaperMonitor>();
            for(uint i=0; i<count; i++) {
                string id; WallpaperRect r;
                hr = d.GetMonitorDevicePathAt(i, out id);
                if (hr != 0 || String.IsNullOrEmpty(id)) {
                    Console.Error.WriteLine("Skipping monitor index {0}: GetMonitorDevicePathAt returned 0x{1:X8}", i, hr);
                    continue;
                }
                hr = d.GetMonitorRECT(id, out r);
                if (hr != 0) {
                    Console.Error.WriteLine("Skipping monitor index {0}: GetMonitorRECT returned 0x{1:X8}", i, hr);
                    continue;
                }
                if(r.Right>r.Left && r.Bottom>r.Top) {
                    var monitor = new WallpaperMonitor { Id=id, Left=r.Left, Top=r.Top,
                        Width=r.Right-r.Left, Height=r.Bottom-r.Top };
                    FindDisplay(monitor);
                    result.Add(monitor);
                }
            }
            if (result.Count == 0) throw new InvalidOperationException("No active monitor rectangles returned by DesktopWallpaper; see preceding diagnostics.");
            return result.ToArray();
        } finally {
            if (d != null) Marshal.ReleaseComObject(d);
            if(old != IntPtr.Zero) SetThreadDpiAwarenessContext(old);
        }
    }
    public static void Apply(string id, string path, bool preservePosition) {
        var d = Open();
        try {
            if (!preservePosition) d.SetPosition(4);
            d.SetWallpaper(id, path);
        }
        finally { Marshal.ReleaseComObject(d); }
    }
}
'@
if ($Mode -eq 'List') {
    try {
        ConvertTo-Json -InputObject @([DesktopControl]::List()) -Compress
    } catch {
        [Console]::Error.WriteLine($_.Exception.ToString())
        exit 1
    }
} else {
    $items = Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($item in $items) {
        [DesktopControl]::Apply($item.Id, $item.Path, $PreservePosition.IsPresent)
    }
}
