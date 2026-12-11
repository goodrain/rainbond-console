from django.urls import re_path

from console.views.alarm_sso import AlarmSessionContextView

urlpatterns = [
    re_path(r'^regions/(?P<region_name>[\w\-]+)/plugins/rainbond-enterprise-alarm/session-context$',
            AlarmSessionContextView.as_view()),
]
