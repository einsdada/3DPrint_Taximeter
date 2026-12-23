"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

admin.site.index_template = 'admin/printquote_index.html'
admin.site.site_header = '3D 打印管理'
admin.site.site_title = '3D 打印计费系统'
admin.site.index_title = '管理后台工作台'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('taximeter.api_urls')),
    path('', TemplateView.as_view(template_name='index.html'), name='home'),
]
