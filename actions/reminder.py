# actions/reminder.py

import subprocess
import os
import sys
from datetime import datetime


def reminder(
    parameters: dict,
    response: str | None = None,
    player=None,
    session_memory=None
) -> str:
    """
    Sets a timed reminder using Windows Task Scheduler.

    parameters:
        - date    (str) YYYY-MM-DD
        - time    (str) HH:MM
        - message (str)

    Returns a result string — Live API voices it automatically.
    No edge_speak needed.
    """

    date_str = parameters.get("date")
    time_str = parameters.get("time")
    message  = parameters.get("message", "Reminder")

    if not time_str:
        time_str = "09:00"

    if not date_str:
        return "I need a date to set a reminder."

    try:
        target_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")

        if target_dt <= datetime.now():
            return "That time is already in the past."

        task_name    = f"MARKReminder_{target_dt.strftime('%Y%m%d_%H%M')}"
        safe_message = message.replace('"', '').replace("'", "").strip()[:200]

        python_exe = sys.executable
        if python_exe.lower().endswith("python.exe"):
            pythonw = python_exe.replace("python.exe", "pythonw.exe")
            if os.path.exists(pythonw):
                python_exe = pythonw

        temp_dir      = os.environ.get("TEMP", "C:\\Temp")
        notify_script = os.path.join(temp_dir, f"{task_name}.pyw")
        project_root  = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..")
        )

        script_code = f'''import sys, os, time
sys.path.insert(0, r"{project_root}")

try:
    import winsound
    for freq in [800, 1000, 1200]:
        winsound.Beep(freq, 200)
        time.sleep(0.1)
except Exception:
    pass

try:
    from win10toast import ToastNotifier
    ToastNotifier().show_toast(
        "MARK Reminder",
        "{safe_message}",
        duration=15,
        threaded=False
    )
except Exception:
    try:
        import subprocess
        subprocess.run(["msg", "*", "/TIME:30", "{safe_message}"], shell=True)
    except Exception:
        pass

time.sleep(3)
try:
    os.remove(__file__)
except Exception:
    pass
'''
        with open(notify_script, "w", encoding="utf-8") as f:
            f.write(script_code)

        xml_content = f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>MARK Reminder: {safe_message}</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>{target_dt.strftime("%Y-%m-%dT%H:%M:%S")}</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>
  </Triggers>
  <Actions>
    <Exec>
      <Command>{python_exe}</Command>
      <Arguments>"{notify_script}"</Arguments>
    </Exec>
  </Actions>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>true</WakeToRun>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Principals>
    <Principal>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
</Task>'''

        xml_path = os.path.join(temp_dir, f"{task_name}.xml")
        with open(xml_path, "w", encoding="utf-16") as f:
            f.write(xml_content)

        result = subprocess.run(
            f'schtasks /Create /TN "{task_name}" /XML "{xml_path}" /F',
            shell=True, capture_output=True, text=True
        )

        try:
            os.remove(xml_path)
        except Exception:
            pass

        if result.returncode != 0:
            err = result.stderr.strip() or result.stdout.strip()
            print(f"[Reminder] ❌ schtasks failed: {err}")
            try:
                os.remove(notify_script)
            except Exception:
                pass
            return "I couldn't schedule the reminder due to a system error."

        if player:
            player.write_log(f"[reminder] set for {date_str} {time_str}")

        return f"Reminder set for {target_dt.strftime('%B %d at %I:%M %p')}."

    except ValueError:
        return "I couldn't understand that date or time format."

    except Exception as e:
        return f"Something went wrong while scheduling the reminder: {str(e)[:80]}"


def get_reminders(
    parameters: dict,
    player=None,
    session_memory=None
) -> str:
    """
    Retrieves scheduled reminders using Windows Task Scheduler.
    
    parameters: 
        - date (str, optional): YYYY-MM-DD
        
    Returns an audible list string of reminders.
    """
    import csv
    import io
    
    target_date = parameters.get("date", "")
    
    try:
        result = subprocess.run(
            'schtasks /query /fo csv /v /nh',
            shell=True, capture_output=True, text=True
        )
        
        if result.returncode != 0:
            return "I couldn't access the task scheduler to fetch your reminders."
            
        reminders_list = []
        reader = csv.reader(io.StringIO(result.stdout.strip()))
        
        for parts in reader:
            if len(parts) > 10:
                task_name = parts[1].strip('\\')
                if task_name.startswith("MARKReminder_"):
                    # Format: MARKReminder_YYYYMMDD_HHMM
                    ts_str = task_name.replace("MARKReminder_", "")
                    
                    if len(ts_str) >= 13 and "_" in ts_str:
                        date_part = ts_str.split("_")[0]
                        time_part = ts_str.split("_")[1]
                        
                        formatted_date = f"{date_part[:4]}-{date_part[4:6]}-{date_part[6:8]}"
                        
                        if target_date and target_date != formatted_date:
                            continue
                            
                        formatted_time = f"{time_part[:2]}:{time_part[2:]}"
                        
                        comment = parts[10]
                        msg = comment.replace("MARK Reminder:", "").strip()
                        if not msg:
                            msg = "Reminder"
                            
                        reminders_list.append(f"{formatted_date} at {formatted_time}: {msg}")
                        
        if not reminders_list:
            if target_date:
                return f"You don't have any scheduled reminders for {target_date}."
            return "You don't currently have any scheduled reminders."
            
        response_str = "Here are your reminders:\n"
        for i, r in enumerate(reminders_list, 1):
            response_str += f"{i}. {r}\n"
            
        return response_str.strip()

    except Exception as e:
        return f"Something went wrong while fetching your reminders: {str(e)[:80]}"

def delete_reminder(
    parameters: dict,
    player=None,
    session_memory=None
) -> str:
    """
    Deletes a scheduled reminder using Windows Task Scheduler.
    
    parameters: 
        - date (str): YYYY-MM-DD
        - time (str): HH:MM
        
    Returns an audible list string of the deletion result.
    """
    
    date_str = parameters.get("date")
    time_str = parameters.get("time")

    if not date_str or not time_str:
        return "I need both date and time to delete a reminder."

    try:
        from datetime import datetime
        target_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        task_name = f"MARKReminder_{target_dt.strftime('%Y%m%d_%H%M')}"
        
        result = subprocess.run(
            f'schtasks /Delete /TN "{task_name}" /F',
            shell=True, capture_output=True, text=True
        )

        if result.returncode != 0:
            if "The system cannot find the file specified" in result.stderr or "ERROR: The specified task name" in result.stderr:
                return f"I couldn't find a reminder for {date_str} {time_str}."
            return f"I couldn't delete the reminder due to a system error: {result.stderr.strip()}"
            
        if player:
            player.write_log(f"[reminder] deleted for {date_str} {time_str}")

        return f"Reminder for {target_dt.strftime('%B %d at %I:%M %p')} has been deleted."
        
    except ValueError:
        return "I couldn't understand that date or time format. Please use YYYY-MM-DD for date and HH:MM for time."
    except Exception as e:
        return f"Something went wrong while deleting the reminder: {str(e)[:80]}"