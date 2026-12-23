using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Windows.Services.Store;
[ComImport,Guid("3E68D4BD-7135-4D10-8018-9FB6D9F33FA1"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IInitializeWithWindow { void Initialize(IntPtr hwnd); }
class Update : Form {
    bool install;
    Update(bool start) {
        install=start;
        Text="Miqat · Microsoft Store";
        Width=420; Height=115; StartPosition=FormStartPosition.CenterScreen;
        ShowInTaskbar=start; FormBorderStyle=FormBorderStyle.FixedDialog;
        Controls.Add(new Label{Text="Microsoft Store  ·  صلاتي", Dock=DockStyle.Fill, TextAlign=System.Drawing.ContentAlignment.MiddleCenter});
        if (!start) Opacity=0;
    }
    protected override async void OnShown(EventArgs e) {
        base.OnShown(e);
        int code=3;
        try {
            var context=StoreContext.GetDefault();
            ((IInitializeWithWindow)(object)context).Initialize(Handle);
            var list=await context.GetAppAndOptionalStorePackageUpdatesAsync();
            if(list.Count==0) code=0;
            else if(!install) code=10;
            else {
                var result=await context.RequestDownloadAndInstallStorePackageUpdatesAsync(list);
                code=result.OverallState==StorePackageUpdateState.Completed ? 11 : 4;
            }
        } catch(Exception) {code=3;}
        Environment.ExitCode=code;
        Close();
    }
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles();
        Application.Run(new Update(args.Length>0 && args[0]=="install"));
    }
}
