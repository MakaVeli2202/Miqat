from test_language import WindowTest
import main as m
class WorldTest(WindowTest):
 def test_world(self):
  a=self.app
  self.assertEqual(len(m.COUNTRY_OPTIONS),250)
  for code,city,search in [('JP','Tokyo','توك'),('BR','São Paulo','sao pau'),('US','New York','نيويورك'),('NZ','Auckland','auck')]:
   country=next(v['api'] for v in m.COUNTRY_OPTIONS.values() if v['code']==code)
   a.country.set(country)
   a.update_city_options(True)
   a.city.set(search)
   a.filter_cities()
   ar=m.directory(code)[1][city][0]
   self.assertIn(ar,a.city_box['values'])
   a.city.set(ar)
   self.assertEqual(a.city_api(),city)

