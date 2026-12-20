Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$ae=[System.Windows.Automation.AutomationElement]
function EdgeWindows { $ae::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,(New-Object System.Windows.Automation.PropertyCondition($ae::ClassNameProperty,'Chrome_WidgetWin_1'))) | Where-Object {(Get-Process -Id $_.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName -eq 'msedge'} }
function Controls($r,$kind){ $c=New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,[System.Windows.Automation.ControlType]::$kind); $r.FindAll([System.Windows.Automation.TreeScope]::Descendants,$c) }
function ReadUrl($r){try{$r.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value}catch{}}

$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$req=[Console]::ReadLine() | ConvertFrom-Json
$window=$null
$failure='Edge could not load the requested YouTube Music page.'
function Stop-Import($reason){$script:failure=$reason;throw $reason}
function Exact($kind,$name){
 $condition=New-Object System.Windows.Automation.AndCondition(
    (New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty,[System.Windows.Automation.ControlType]::$kind)),
    (New-Object System.Windows.Automation.PropertyCondition($ae::NameProperty,$name)))
 $doc.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)
}
function One($kind,$name){
 $all=@(Exact $kind $name)
 if($all.Count -ne 1){Stop-Import "Expected exactly one $name control. Check the English YouTube Music interface."}
 $all[0]
}
function Press($el){
 $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
 Start-Sleep -Milliseconds 600
}
function Assert-Page {
 foreach($warning in 'Too many requests','Try again later','Something went wrong'){
  if(Exact Text $warning){Stop-Import "YouTube Music reported $warning. Wait before running a fresh preview."}
 }
 if((ReadUrl $doc) -cne $url){Stop-Import 'The active page changed. Preview again.'}
}
function Open-Page {
 $existing=@(EdgeWindows|ForEach-Object {$_.Current.NativeWindowHandle})
 $exe=@("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe","$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe","$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe") | Where-Object {Test-Path -LiteralPath $_} | Select-Object -First 1
 if(!$exe){Stop-Import 'Microsoft Edge is not installed.'}
 Start-Process -FilePath $exe -ArgumentList "--app=$url" -WindowStyle Normal
 for($i=0;$i -lt 40;$i++){
  Start-Sleep -Milliseconds 400
  foreach($w in (EdgeWindows|Where-Object {$_.Current.NativeWindowHandle -notin $existing})){
   foreach($page in (Controls $w Document)){
    if((ReadUrl $page) -ceq $url){
     $script:window=$w
     $script:doc=$page
     return
    }
   }
  }
 }
 Stop-Import 'No dedicated Edge window loaded the exact URL. Check the default Edge profile and sign-in.'
}
function Read-Library {
 $seen=@{}
 foreach($link in (Controls $doc Hyperlink)){
  $href=ReadUrl $link
  if($href -cmatch '^https://music\.youtube\.com/playlist\?list=(PL[\w-]+)$'){
   $id=$Matches[1]
   $name=$link.Current.Name
   if($name -and $name -notmatch '^Play .* Action menu$'){
    $seen["$id/$name"]=@{id=$id;name=$name}
   }
  }
 }
 if(!$seen.Count){Stop-Import 'Empty or unreadable library. Check the signed-in Edge profile.'}
 return @{items=@($seen.Values)}
}
function Read-Tracks {
 if($doc.Current.Name -cne $req.name){Stop-Import 'Playlist title changed. Refresh the plan.'}
 $null=One Button 'Edit playlist'
 $counts=@(Controls $doc Text | Where-Object {$_.Current.Name -match '^[\d,]+ (tracks?|songs?)$'})
 if($counts.Count -ne 1){Stop-Import 'Cannot verify the displayed playlist count.'}
 $count=[int]($counts[0].Current.Name.Split(' ')[0].Replace(',',''))
 $previous=-1
 for($i=0;$i -lt 70;$i++){
  $ids=@()
  $last=$null
  foreach($link in (Controls $doc Hyperlink)){
   $href=ReadUrl $link
   if($href -cmatch '^https://music\.youtube\.com/watch\?v=([\w-]{11})&list=([\w-]+)(&|$)' -and $Matches[2] -ceq $req.id){
    $ids+=$Matches[1]
    $last=$link
   }
  }
  if($ids.Count -eq $count){Assert-Page;return @{videos=$ids;total=$count}}
  if($previous -eq $ids.Count -or !$last){break}
  $previous=$ids.Count
  $last.GetCurrentPattern([System.Windows.Automation.ScrollItemPattern]::Pattern).ScrollIntoView()
  Start-Sleep -Seconds 2
 }
 Stop-Import "Incomplete playlist read ($($ids.Count) of $count). Destination skipped or stopped."
}
function New-PrivatePlaylist {
 $lib=Read-Library
 if($lib.items | Where-Object {$_.name -eq $req.name}){Stop-Import 'Playlist already exists. Preview again.'}
 Press (One Button 'New playlist')
 $public=@(Exact Button 'Privacy, Public')
 if($public.Count -eq 1){
  $public[0].GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
  Start-Sleep -Milliseconds 400
  Press (One ListItem 'Private, Only you can view')
 }
 $null=One Button 'Privacy, Private'
 $title=(One Edit 'Title').GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
 if($title.Current.Value){Stop-Import 'Unexpected nonempty playlist title.'}
 $title.SetValue($req.name)
 Start-Sleep -Milliseconds 450
 Assert-Page
 $null=One Button 'Privacy, Private'
 if($title.Current.Value -cne $req.name){Stop-Import 'Playlist name was not accepted.'}
 $script:failure='Creation unconfirmed. Refresh library before any further creation.'
 Press (One Button 'Create')
 for($i=0;$i -lt 20;$i++){
  Start-Sleep -Milliseconds 500
  $page=Controls $window Document|Where-Object {$_.Current.Name -ceq $req.name}|Select-Object -First 1
  if($page -and (ReadUrl $page) -cmatch '^https://music\.youtube\.com/playlist\?list=(PL[\w-]+)$'){
   $created=$Matches[1]
   $script:doc=$page
   if((Exact Text 'Private') -and (Exact Button 'Edit playlist')){return @{id=$created}}
  }
 }
 Stop-Import $script:failure
}
function Add-Recording {
 $pause=@(Exact Button 'Pause')
 if($pause.Count -eq 1){Press $pause[0]}
 Assert-Page
 $buttons=@(Controls $doc Button)
 $next=@($buttons|Where-Object {$_.Current.Name -eq 'Next'})
 if($next.Count -ne 1){Stop-Import 'Player is not ready.'}
 $menus=@($buttons|Where-Object {$_.Current.Name -eq 'Action menu' -and [math]::Abs($_.Current.BoundingRectangle.Y-$next[0].Current.BoundingRectangle.Y) -lt 25})
 if($menus.Count -ne 1){Stop-Import 'Cannot identify the current track menu.'}
 Press $menus[0]
 Press (One MenuItem 'Save to playlist')
 Start-Sleep -Milliseconds 850
 $null=One Text 'Save to playlist'
 $prefix=[regex]::Escape($req.name)
 $targets=@(Controls $doc Button|Where-Object {$_.Current.Name -cmatch "^$prefix [\d,]+ (tracks?|songs?)$"})
 if($targets.Count -ne 1){Stop-Import 'Destination absent or ambiguous in Save to playlist.'}
 $target=$targets[0]
 $actual=[int]($target.Current.Name.Substring($req.name.Length+1).Split(' ')[0].Replace(',',''))
 if($actual -ne $req.count){Stop-Import 'Destination count changed. Recheck membership.'}
 Assert-Page
 if($req.action -eq 'inspect'){return @{ready=$true}}
 $script:failure='Save unconfirmed. Read the destination again before retrying.'
 Press $target
 Start-Sleep -Milliseconds 950
 if((Exact Text 'Save to playlist') -or (Exact Button 'Add anyway')){Stop-Import $script:failure}
 return @{submitted=$true}
}
try {
 $url='https://music.youtube.com/library/playlists'
 if($req.action -eq 'tracks'){
  if($req.id -cnotmatch '^PL[a-zA-Z0-9_-]+$'){Stop-Import 'Invalid playlist ID.'}
  $url="https://music.youtube.com/playlist?list=$($req.id)"
 }elseif($req.action -in 'add','inspect'){
  if($req.video -cnotmatch '^[a-zA-Z0-9_-]{11}$'){Stop-Import 'Invalid song ID.'}
  $url="https://music.youtube.com/watch?v=$($req.video)"
 }
 Open-Page
 $failure='Page not ready. Check sign-in, connectivity, or a YouTube rate limit.'
 for($i=0;$i -lt 30;$i++){
  if((Exact Button 'New playlist') -or (Exact Button 'Edit playlist') -or (Exact Button 'Next')){break}
  Start-Sleep -Milliseconds 400
 }
 Start-Sleep -Milliseconds 1100
 Assert-Page
 $result=switch($req.action){
  'library' {Read-Library}
  'tracks' {Read-Tracks}
  'create' {New-PrivatePlaylist}
  'add' {Add-Recording}
  'inspect' {Add-Recording}
  default {Stop-Import 'Unsupported operation.'}
 }
 $result | ConvertTo-Json -Depth 5 -Compress
} catch {
 @{error=$failure;line=$_.InvocationInfo.ScriptLineNumber} | ConvertTo-Json -Compress
} finally {
 if($window){
  try {
   $owned=Controls $window Document|Where-Object {(ReadUrl $_) -like 'https://music.youtube.com/*'}
   if($owned -and !(Controls $window TabItem)){$window.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()}
  }catch{}
 }
}
