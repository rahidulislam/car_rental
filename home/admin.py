from django.contrib import admin

from home.models import Banner, Feature, FeatureItem, OfficeTimeLocation, SocialMedia

# Register your models here.
admin.site.register(SocialMedia)
admin.site.register(OfficeTimeLocation)
admin.site.register(Banner)
admin.site.register(Feature)
admin.site.register(FeatureItem)
