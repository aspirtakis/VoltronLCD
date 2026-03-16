#!/bin/bash
# Boot splash — show VOLTRON.NL centered on black screen
clear
# Hide cursor
printf '\033[?25l'
# Blue bold text
printf '\033[34;1m'
# Move to center of screen
ROWS=$(tput lines 2>/dev/null || echo 30)
COLS=$(tput cols 2>/dev/null || echo 80)
ROW=$((ROWS / 2))
COL=$(( (COLS - 10) / 2 ))
printf "\033[${ROW};${COL}H"
echo "VOLTRON.NL"
# Reset
printf '\033[0m'
