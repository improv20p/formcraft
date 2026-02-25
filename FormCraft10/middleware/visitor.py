from django.utils.deprecation import MiddlewareMixin
from formsapp.models import Visit

class VisitorLogMiddleware(MiddlewareMixin):
    def process_response(self, request, response):
        try:
            path = request.path
            if path.startswith('/forms/'):
                ua = request.META.get('HTTP_USER_AGENT')
                ref = request.META.get('HTTP_REFERER')
                ip = (request.META.get('HTTP_X_FORWARDED_FOR','').split(',')[0].strip()
                      or request.META.get('REMOTE_ADDR'))
                lat = request.POST.get('geo_lat') or request.GET.get('geo_lat')
                lng = request.POST.get('geo_lng') or request.GET.get('geo_lng')
                Visit.objects.create(
                    path=path,
                    referrer=ref or None,
                    user_agent=ua or None,
                    ip=ip or None,
                    lat=float(lat) if lat else None,
                    lng=float(lng) if lng else None,
                )
        except Exception:
            pass
        return response
