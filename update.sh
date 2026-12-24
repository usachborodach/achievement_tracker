ssh myfirstvps '
  cd achievement_tracker
  git pull
  systemctl restart achievement_tracker
'