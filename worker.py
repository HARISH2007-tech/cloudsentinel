import os, sys, time
parent = os.getppid()
print(f"{sys.argv[1]} started")
while os.getppid() == parent:   # stands in for a real service
    time.sleep(1)
