; KlinikKoç kurulum sihirbazı (Inno Setup 6). Derleme: python kurulum/derle.py --kurulum
; (derle.py şu tanımları verir: Surum, Exe, Simge, Cikis, Lisans).
;
; Yerleşim: program (KlinikKoc.exe, gömülü Python) Program Files'ta; KlinikKoç'un dosyaları, dersler, ses ve dil
; paketleri kullanıcının %LOCALAPPDATA%\KlinikKoc klasöründe (program ilk açılışta oraya açar; bkz. kurulum/klinikkoc.py).
; Güncelleme yalnız Program Files'taki programı değiştirir; paketler ve dersler yerinde kalır.

#ifndef Surum
  #define Surum "0.0.0"
#endif
#ifndef Cikis
  #define Cikis "derleme\dist"
#endif

[Setup]
AppId={{8C1F3E8A-6B52-4D57-9C1E-4B6A2F0D7A11}
AppName=KlinikKoç
AppVersion={#Surum}
AppVerName=KlinikKoç {#Surum}
AppPublisher=KlinikKoç katkıcıları
AppPublisherURL=https://github.com/drkemalustun-source/Klinikkoc
DefaultDirName={autopf}\KlinikKoç
DisableProgramGroupPage=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
OutputDir={#Cikis}
OutputBaseFilename=KlinikKoc-Kurulum
#ifdef Simge
SetupIconFile={#Simge}
#endif
#ifdef Lisans
LicenseFile={#Lisans}
#endif
UninstallDisplayIcon={app}\KlinikKoc.exe
UninstallDisplayName=KlinikKoç
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Messages]
tr.FinishedLabel=KlinikKoç kuruldu.%n%nClaude masaüstü uygulaması açıksa TAMAMEN kapatıp yeniden açın (saatin yanındaki ^ işareti › Claude simgesi › sağ tık › Çık). KlinikKoç araçları Claude'da ancak böyle görünür.

[Tasks]
Name: "masaustu"; Description: "Masaüstüne KlinikKoç kısayolu koy"

[Files]
Source: "{#Exe}"; DestDir: "{app}"; DestName: "KlinikKoc.exe"; Flags: ignoreversion; AfterInstall: KurulumJsonYaz

[Icons]
Name: "{autoprograms}\KlinikKoç"; Filename: "{app}\KlinikKoc.exe"
Name: "{autodesktop}\KlinikKoç"; Filename: "{app}\KlinikKoc.exe"; Tasks: masaustu

[Run]
; KlinikKoç'un hazırlanması ve ses/dil paketleri [Code] PaketleriKur'da (sihirbazın kendi sayfasında, günlükle).
Filename: "{app}\KlinikKoc.exe"; Description: "KlinikKoç'u şimdi aç"; Flags: runasoriginaluser nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\kurulum.json"

[Code]
const
  PAKETLER = 'piper,pocket,duyu,anlam,pdf';
  VARSAYILAN = '1,0,1,1,1';

var
  TurSayfasi: TInputOptionWizardPage;
  PaketSayfasi: TInputOptionWizardPage;
  SilPaket, SilVeri: Boolean;

function Parca(S: String; I: Integer): String;
var P: Integer;
begin
  S := S + ',';
  while I > 0 do begin
    P := Pos(',', S);
    Delete(S, 1, P);
    I := I - 1;
  end;
  Result := Copy(S, 1, Pos(',', S) - 1);
end;

procedure InitializeWizard;
var I: Integer; Onceki: String;
begin
  TurSayfasi := CreateInputOptionPage(wpSelectDir, 'Sürüm', 'Hangi KlinikKoç kurulsun?',
    'Öğrenciler için öğrenci sürümünü seçin. Öğretmen sürümünde ders hazırlama sihirbazı ve öğretmen araçları da vardır.',
    True, False);
  TurSayfasi.Add('Öğrenci sürümü: ders çalışma, canlı tahta, sınav');
  TurSayfasi.Add('Öğretmen sürümü: bunlara ek olarak ders hazırlama');
  TurSayfasi.SelectedValueIndex := StrToIntDef(GetPreviousData('Tur', '0'), 0);

  PaketSayfasi := CreateInputOptionPage(TurSayfasi.ID, 'Ses ve dil paketleri', 'Hangileri indirilsin?',
    'Kurulumun sonunda internetten bir kez iner; seçmediklerinizi sonra KlinikKoç penceresinde Yardım › Ses ve dil paketlerini kur ile kurabilirsiniz. Paketler güncellemede silinmez.',
    False, False);
  PaketSayfasi.Add('Türkçe ses: Piper (~90 MB)');
  PaketSayfasi.Add('Doğal Türkçe ses: Pocket (~1,5 GB; daha doğal kadın ve erkek sesleri)');
  PaketSayfasi.Add('Sesle yazma: Duyu (~170 MB; konuşmanız bilgisayardan çıkmaz)');
  PaketSayfasi.Add('Anlam araması (~250 MB; Türkçe soruyla İngilizce makalede arama)');
  PaketSayfasi.Add('PDF okuma (~20 MB)');
  Onceki := GetPreviousData('PaketSecimi', VARSAYILAN);
  for I := 0 to 4 do
    PaketSayfasi.Values[I] := Parca(Onceki, I) = '1';
end;

function SecilenPaketler(Param: String): String;
var I: Integer;
begin
  Result := ExpandConstant('{param:PAKETLER|}');  { deneme / toplu kurulum: /PAKETLER=piper,pdf }
  if Result <> '' then Exit;
  if WizardSilent then begin
    Result := 'atla';  { sessiz güncelleme: paketlere dokunulmaz }
    Exit;
  end;
  Result := '';
  for I := 0 to 4 do
    if PaketSayfasi.Values[I] then begin
      if Result <> '' then Result := Result + ',';
      Result := Result + Parca(PAKETLER, I);
    end;
  if Result = '' then Result := 'yok';
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
var I: Integer; S: String;
begin
  SetPreviousData(PreviousDataKey, 'Tur', IntToStr(TurSayfasi.SelectedValueIndex));
  S := '';
  for I := 0 to 4 do begin
    if I > 0 then S := S + ',';
    if PaketSayfasi.Values[I] then S := S + '1' else S := S + '0';
  end;
  SetPreviousData(PreviousDataKey, 'PaketSecimi', S);
end;

function SecilenTur: String;
var P: String;
begin
  P := ExpandConstant('{param:TUR|}');
  if P <> '' then Result := P
  else if TurSayfasi.SelectedValueIndex = 1 then Result := 'ogretmen'
  else Result := 'ogrenci';
end;

{ ---------- Ses ve dil paketleri: sihirbazın içinde, canlı günlükle ---------- }

var
  IlerlemeSayfasi: TOutputProgressWizardPage;
  Gunluk: TNewMemo;
  Adim, AdimSayisi: Integer;
  Ozet, KlinikKocKlasoru: String;
  OzetteMi: Boolean;

procedure GunlukSatiri(const S: String; const Error, FirstLine: Boolean);
var P, Q: Integer; Kalan: String;
begin
  { Program her adımın başında "### i/n Ad" yazar: ilerleme çubuğu ve başlık buradan sürülür. }
  if OzetteMi and (Trim(S) <> '') then Ozet := Ozet + S + #13#10;
  if Copy(S, 1, 10) = '### bitti ' then OzetteMi := True;
  if Copy(S, 1, 10) = '### klasor' then KlinikKocKlasoru := Trim(Copy(S, 12, Length(S)));
  if Copy(S, 1, 4) = '### ' then begin
    Kalan := Copy(S, 5, Length(S));
    P := Pos('/', Kalan);
    Q := Pos(' ', Kalan);
    if (P > 0) and (Q > P) and (Copy(Kalan, 1, 5) <> 'bitti') then begin
      Adim := StrToIntDef(Copy(Kalan, 1, P - 1), 1);
      AdimSayisi := StrToIntDef(Copy(Kalan, P + 1, Q - P - 1), 1);
      IlerlemeSayfasi.SetText(Format('%d/%d: %s', [Adim, AdimSayisi, Copy(Kalan, Q + 1, Length(Kalan))]), '');
    end;
  end;
  if Trim(S) <> '' then begin
    Gunluk.Lines.Add(S);
    while Gunluk.Lines.Count > 500 do Gunluk.Lines.Delete(0);
    Gunluk.SelStart := Length(Gunluk.Text);  { son satıra kaydır }
  end;
  if AdimSayisi > 0 then
    IlerlemeSayfasi.SetProgress(Adim - 1, AdimSayisi)  { sihirbazı canlı tutar }
  else
    IlerlemeSayfasi.SetProgress(0, 1);
end;

procedure PaketleriKur;
var R, I: Integer; Secilen: String; Satirlar: TArrayOfString;
begin
  Secilen := SecilenPaketler('');
  { /GUNLUKSAYFASI=1: sessiz kurulumda da sayfayı göster (deneme için) }
  if (WizardSilent and (ExpandConstant('{param:GUNLUKSAYFASI|0}') <> '1')) or (Secilen = 'atla') then begin
    { Sessiz kurulum/güncelleme: KlinikKoç klasörü ve Claude kaydı; paketlere dokunulmaz }
    Exec(ExpandConstant('{app}\KlinikKoc.exe'), '--kurulum-hazirla ' + Secilen + ' --ciktiya', '', SW_HIDE,
         ewWaitUntilTerminated, R);
    Exit;
  end;
  IlerlemeSayfasi := CreateOutputProgressPage('KlinikKoç hazırlanıyor',
    'KlinikKoç Claude''a ekleniyor ve seçtiğiniz ses ve dil paketleri indirilip kuruluyor. İnternet hızına göre birkaç dakika sürebilir; bu sırada sihirbazı kapatmayın.');
  Gunluk := TNewMemo.Create(IlerlemeSayfasi);
  Gunluk.Parent := IlerlemeSayfasi.Surface;
  Gunluk.Left := 0;
  Gunluk.Top := IlerlemeSayfasi.ProgressBar.Top + IlerlemeSayfasi.ProgressBar.Height + ScaleY(12);
  Gunluk.Width := IlerlemeSayfasi.SurfaceWidth;
  Gunluk.Height := IlerlemeSayfasi.SurfaceHeight - Gunluk.Top;
  Gunluk.ScrollBars := ssVertical;
  Gunluk.ReadOnly := True;
  Gunluk.WordWrap := False;
  Gunluk.Font.Name := 'Consolas';
  Gunluk.Font.Size := 8;
  Adim := 0;
  AdimSayisi := 0;
  IlerlemeSayfasi.SetText('Başlıyor...', '');
  IlerlemeSayfasi.Show;
  try
    if not ExecAndLogOutput(ExpandConstant('{app}\KlinikKoc.exe'), '--kurulum-hazirla ' + Secilen + ' --ciktiya', '',
                            SW_HIDE, ewWaitUntilTerminated, R, @GunlukSatiri) then
      Gunluk.Lines.Add('KlinikKoç çalıştırılamadı: ' + SysErrorMessage(R));
    IlerlemeSayfasi.SetProgress(1, 1);
    IlerlemeSayfasi.SetText('Bitti.', '');
    if KlinikKocKlasoru <> '' then begin
      ForceDirectories(KlinikKocKlasoru + '\.pencere');
      SetArrayLength(Satirlar, Gunluk.Lines.Count);
      for I := 0 to Gunluk.Lines.Count - 1 do Satirlar[I] := Gunluk.Lines[I];
      SaveStringsToUTF8File(KlinikKocKlasoru + '\.pencere\kurulum-gunlugu.txt', Satirlar, False);
    end;
    Sleep(1500);
  finally
    IlerlemeSayfasi.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then PaketleriKur;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  { Bitiş sayfası: paketlerin sonucu ve günlüğün yeri }
  if (CurPageID = wpFinished) and (Ozet <> '') then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + 'Ses ve dil paketleri:' + #13#10 +
      Ozet + 'Ayrıntılı günlük: ' + KlinikKocKlasoru + '\.pencere\kurulum-gunlugu.txt';
end;

procedure KurulumJsonYaz;
begin
  { Program bu dosyayı görünce "kurulu program" kipinde çalışır (bkz. kurulum/klinikkoc.py kurulum_ayari) }
  SaveStringToFile(ExpandConstant('{app}\kurulum.json'), '{"tur": "' + SecilenTur + '"}', False);
end;

{ ---------- Kaldırma ---------- }

function ParametreVar(Ad: String): Boolean;
var I: Integer;
begin
  { Kaldırıcıda param sabiti yok: komut satırı elle taranır (ör. sessiz kaldırma: /PAKETLERISIL=1, /VERIYISIL=1). }
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/' + Ad + '=1') = 0 then Result := True;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  SilPaket := ParametreVar('PAKETLERISIL');
  SilVeri := ParametreVar('VERIYISIL');
  if UninstallSilent then Exit;
  SilPaket := MsgBox('İndirilen ses ve dil paketleri de silinsin mi? (en çok ~2 GB)' + #13#10#13#10 +
    'Hayır derseniz KlinikKoç yeniden kurulunca yeniden indirmeye gerek kalmaz.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
  SilVeri := MsgBox('Dersleriniz ve kayıtlarınız (ilerleme, karne, raporlar) da silinsin mi?' + #13#10#13#10 +
    'Bu geri alınamaz. Emin değilseniz Hayır deyin; KlinikKoç yeniden kurulunca kaldığınız yerden sürer.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var R: Integer; Sil: String;
begin
  if CurUninstallStep = usUninstall then begin
    { Program dosyaları silinmeden önce, programın kendisi: Claude'daki klinik-koc kaydını kaldırır ve istenirse
      paketleri / verileri siler (yerleri program bilir: kurulum/klinikkoc.py kaldirma_hazirla). Kaldırmada
      ExecAsOriginalUser yok; yönetici izniyle (UAC, aynı hesap) çalışır. Başka bir yönetici hesabıyla kaldırılırsa
      o hesabın klasörlerine bakılır ve kullanıcının dosyaları yerinde kalır. }
    Sil := '';
    if SilPaket then Sil := 'paketler';
    if SilVeri then Sil := 'veri';
    Log('KlinikKoç kaldırma hazırlığı: sil=' + Sil);
    if Exec(ExpandConstant('{app}\KlinikKoc.exe'), '--kaldirma-hazirla ' + Sil, '', SW_HIDE, ewWaitUntilTerminated, R) then
      Log('KlinikKoc.exe çıkış kodu: ' + IntToStr(R))
    else
      Log('KlinikKoc.exe çalıştırılamadı: ' + SysErrorMessage(R));
  end;
end;
